"""Инициализация и сохранение страницы двух изменяемых указателей рёбер.

Документация: ../../../Docs/PreviewRootSamples.md#рабочая-страница-указателей-рёбер
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectPreviewHLPageFlow import transfer_h

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
BRANCH = r'(JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})'


def trace(code, ranges, start, stops, pointer_load=None, early_exit=None):
    body = {row['address']: row for row in code
            if any(first <= row['address'] < end for first, end in ranges)}
    pending, visited, reads, writes = deque([(start, None, None)]), set(), {}, {}
    while pending:
        pc, high, alternate = pending.popleft()
        if (pc, high, alternate) in visited:
            continue
        visited.add((pc, high, alternate))
        row = body[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if '(HL)' in operation:
            assert operation in ('LD A,(HL)', 'LD E,(HL)', 'CP (HL)')
            assert high == 0xC8, (pc, high, alternate)
            reads[pc] = high
        write = re.fullmatch(r'LD \(#(D290|D358)\),HL', operation)
        if write:
            assert high == 0xC8
            writes[pc] = int(write[1], 16)
        if pc in stops:
            continue
        branch = re.fullmatch(BRANCH, operation)
        if branch:
            _, condition, target_hex = branch.groups()
            successors = [int(target_hex, 16)]
            if condition:
                successors.append(following)
        elif operation.startswith('DJNZ '):
            successors = [following, int(operation[-4:], 16)]
        else:
            if pc == pointer_load:
                assert operation == 'LD HL,#0000'
                high = 0xC8
            elif operation == 'EXX':
                # Обмен двух наборов не уничтожает H, второй EXX возвращает прежний основной H.
                high, alternate = alternate, high
            else:
                high = transfer_h(operation, high)
            successors = [following]
        for target in successors:
            if target == early_exit:
                continue
            assert target in body, (pc, target)
            pending.append((target, high, alternate))
    # Прямые входы D3D после начала загрузки не должны обходить проверяемую подготовку.
    protected = {byte for row in body.values()
                 for byte in range(row['address'], row['address'] + len(bytes.fromhex(row['hex'])))}
    protected.discard(start)
    for row in code:
        if row['address'] in body:
            continue
        if re.match(r'(?:CALL|JP|JR|DJNZ) ', row['operation']):
            target = re.search(r'#([0-9A-F]{4})$', row['operation'])
            assert not target or int(target[1], 16) not in protected
    return dict(start=start, pointer_high_precondition=0xC8 if pointer_load else None,
        visited_states=len(visited), read_PCs=sorted(reads), writer_PCs=sorted(writes),
        source_ranges=ranges, stop_PCs=sorted(stops), early_exit=early_exit)


def fill_table_reads(code, modified):
    """Страницы таблиц первой строки при уже инициализированных указателях рёбер."""
    start, end = 0xD46A, 0xD4AA
    body = {row['address']: row for row in code if start <= row['address'] < end}
    expected = {0xD472: 0xD1, 0xD475: 0xD1, 0xD47D: 0xC8, 0xD482: 0xCB,
                0xD49F: 0xC9, 0xD4A1: 0xCA, 0xD4A9: 0xC8}
    pc, high, reads = start, None, {}
    while pc < end:
        row = body[pc]
        operation = row['operation']
        if '(HL)' in operation:
            assert operation in ('LD A,(HL)', 'LD E,(HL)', 'LD B,(HL)')
            assert pc in expected and high == expected[pc], (pc, high)
            reads[pc] = [high << 8, (high << 8) + 255]
        if pc in (0xD479, 0xD4A5):
            assert operation == ('LD HL,(#D290)' if pc == 0xD479 else 'LD HL,(#D358)')
            high = 0xC8
        else:
            assert not operation.startswith(('CALL ', 'RST ', 'JP ', 'JR ', 'DJNZ ', 'RET', 'POP '))
            high = transfer_h(operation, high)
        pc += len(bytes.fromhex(row['hex']))
    assert pc == end and set(reads) == set(expected)
    # Проверка прямых обходных входов и зарегистрированных записей во все байты линейного участка.
    for row in code:
        if row['address'] not in body and re.match(r'(?:CALL|JP|JR|DJNZ) ', row['operation']):
            target = re.search(r'#([0-9A-F]{4})$', row['operation'])
            assert not target or not start < int(target[1], 16) < end
    for row in modified:
        if row.get('target_slot') == 6:
            first = 0xC000 + row['target_offset']
            assert not set(range(first, first + row['size'])).intersection(range(start, end))
    return dict(start=start, end_exclusive=end, read_PCs=sorted(reads),
        address_domains={f'{pc:04X}': bounds for pc, bounds in sorted(reads.items())},
        initialized_D290_and_D358_high_C8_required=True,
        arbitrary_low_pointer_and_fill_mode_bytes_allowed_for_address_bound=True)


def mask_read_pages(code):
    """Замкнутость страниц масок при допустимых развёрнутых входах и договорах рёбер."""
    body = {row['address']: row for row in code if 0xD1C0 <= row['address'] < 0xD27D}
    by_pc = {row['address']: row for row in code}
    assert by_pc[0xD4CE]['operation'] == 'LD D,#D1'
    assert by_pc[0xD4D0]['operation'] == 'LD H,#C0'
    assert by_pc[0xD4DC]['operation'] == 'JP #D23A'
    pending = deque([(0xD23A, 0xC0, 0xD1, None, None)])
    visited, reads, helpers = set(), set(), set()
    while pending:
        pc, high, d_high, alternate, d_alternate = state = pending.popleft()
        if pc == 0xD27D or state in visited:
            continue
        visited.add(state)
        assert len(visited) < 10000
        if pc in (0xD28C, 0xD282):
            assert high in (0xC0, 0xC1) and d_high == 0xD1
            helpers.add(pc)
            pending.append((0xD242 if pc == 0xD28C else 0xD24A,
                            high, d_high, None, None))
            continue
        row = body[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if '(HL)' in operation and operation != 'JP (HL)':
            assert operation in ('LD A,(HL)', 'AND (HL)', 'OR (HL)')
            assert high in (0xC0, 0xC1)
            reads.add(pc)
        if operation == 'JP (HL)':
            assert pc == 0xD269 and high == 0xD1 and d_high in (0xC0, 0xC1)
            successors = list(range(0xD1C0, 0xD200, 2))
        elif branch := re.fullmatch(BRANCH, operation):
            _, condition, target = branch.groups()
            successors = [int(target, 16)] + ([following] if condition else [])
        else:
            assert not operation.startswith(('CALL ', 'RST ', 'RET', 'POP ', 'PUSH ', 'JP ', 'JR '))
            if operation == 'EXX':
                high, alternate = alternate, high
                d_high, d_alternate = d_alternate, d_high
            elif operation == 'EX DE,HL':
                high, d_high = d_high, high
            elif operation == 'RES 1,H':
                high = None if high is None else high & ~2
            else:
                high = transfer_h(operation, high)
                if operation.startswith(('LD D,', 'LD DE,', 'INC D', 'DEC D', 'INC DE', 'DEC DE')):
                    raise AssertionError(('unexpected D change', pc, operation))
            successors = [following]
        for target in successors:
            assert target in body or target in (0xD27D, 0xD28C, 0xD282)
            pending.append((target, high, d_high, alternate, d_alternate))
    assert reads == {0xD203, 0xD205, 0xD262, 0xD264, 0xD26C, 0xD270, 0xD274}
    assert helpers == {0xD28C, 0xD282}
    return dict(read_PCs=sorted(reads), address_domain=[0xC000, 0xC1FF], abstract_states=len(visited),
        entry_H=0xC0, entry_D=0xD1, span_targets=list(range(0xD1C0, 0xD200, 2)),
        valid_span_targets_and_edge_helper_H_D_preservation_required=True,
        edge_helper_continuations={'D28C': 0xD242, 'D282': 0xD24A},
        arbitrary_external_entries_and_all_writers_proved=False)


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    functions_bytes = (REPORTS / 'Functions.json').read_bytes()
    code = next(region['instructions'] for region in json.loads(flow_bytes) if region['name'] == 'D3D')
    by_PC = {row['address']: row for row in code}
    original_bytes = (REPORTS / 'PreviewProductReadDomainsInspection.json').read_bytes()
    original = json.loads(original_bytes)
    assert original['passed'] and original['instruction_operations_redecoded_from_original_bytes']
    assert original['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert original['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert original['producer_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectPreviewProductReadDomains.py').read_bytes()).hexdigest()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == original['original_disk_sha256']
    modified_bytes = (REPORTS / 'ModifiedCode.json').read_bytes()
    candidates = []
    for row in json.loads(modified_bytes):
        if row.get('target_slot') != 6:
            continue
        # Пересечение физического диапазона записи с любым байтом обоих операндов указателей.
        written = {0xC000 + row['target_offset'] + byte for byte in range(row['size'])}
        if written.intersection({0xD290, 0xD291, 0xD358, 0xD359}):
            candidates.append(row)
    assert {(row['region'], row['writer'], row['size']) for row in candidates} == {
        ('D3D', pc, 2) for pc in (0xD2A0, 0xD36A, 0xD457, 0xD467)}
    assert len(candidates) == 4
    absolute_writers = set()
    watched = {0xD290, 0xD291, 0xD358, 0xD359}
    for row in code:
        write = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'])
        if not write:
            continue
        target = int(write[1], 16)
        written = {(target + byte) & 65535 for byte in range(1 if write[2] == 'A' else 2)}
        if written.intersection(watched):
            absolute_writers.add(row['address'])
    assert absolute_writers == {0xD2A0, 0xD36A, 0xD457, 0xD467}
    for row in candidates:
        assert row['writer_slot'] == 6 and row['writer_offset'] == row['writer'] - 0xC000
        assert row['target'] == 0xC000 + row['target_offset']
        assert by_PC[row['writer']]['operation'] == f"LD (#{row['target']:04X}),HL"
    initial = trace(code, [(0xD40F, 0xD41B), (0xD427, 0xD46A)],
                    0xD427, {0xD467}, early_exit=0xD280)
    left = trace(code, [(0xD285, 0xD28C), (0xD28F, 0xD2B2)],
                 0xD28F, {0xD2B1}, pointer_load=0xD28F)
    right = trace(code, [(0xD34B, 0xD350), (0xD357, 0xD37C)],
                  0xD357, {0xD37B}, pointer_load=0xD357)
    assert initial['writer_PCs'] == [0xD457, 0xD467]
    assert left['writer_PCs'] == [0xD2A0] and right['writer_PCs'] == [0xD36A]
    reads = sorted(set(initial['read_PCs'] + left['read_PCs'] + right['read_PCs']))
    assert len(reads) == 11
    fill = fill_table_reads(code, json.loads(modified_bytes))
    masks = mask_read_pages(code)
    result = dict(passed=True, original_disk_sha256=original['original_disk_sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        H_transfer_producer_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectPreviewHLPageFlow.py').read_bytes()).hexdigest(),
        decoded_original_report_sha256=sha256(original_bytes).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(),
        registered_writers=candidates, initialization=initial, left_update=left, right_update=right,
        fill_table_reads=fill,
        mask_read_pages=masks,
        all_D3D_absolute_overlapping_writers_checked=True,
        indirect_read_PCs=reads, address_domain=[0xC800, 0xC8FF],
        main_and_alternate_H_tracked_separately=True,
        initialization_then_only_registered_writers_preserve_C8=True,
        original_code_valid_CPU_stack_and_no_external_register_changes_required=True,
        all_indirect_or_unregistered_writers_excluded=False,
        other_region_or_arbitrary_mid_instruction_entries_excluded=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    result['termination_proved'] = False
    (REPORTS / 'PreviewEdgePointerDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('11 чтений C8 и 7 чтений подготовки заливки, четыре зарегистрированных писателя указателей.')
    return result


if __name__ == '__main__':
    inspect()
