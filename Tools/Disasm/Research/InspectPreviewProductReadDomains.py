"""Сохранение H и все прямые вызовы табличных произведений внутри D3D.

Документация: ../../../Docs/PreviewRootSamples.md#страница-табличных-произведений
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import decoder

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
HELPERS = dict(zip((0xD518, 0xD525, 0xD532, 0xD53F), 'EBCD'))
CALLERS = {'ComposePreviewMatrix': 27, 'ProjectPlanarVertexGroup': 4,
           'PreparePreviewVertexProducts': 9, 'BuildPreviewModelMatrix': 16}
BRANCH = r'(CALL|JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})'


def transfer_h(operation, value):
    """Константный H либо None, неизвестные формы не принимаются как сохраняющие H."""
    match = re.fullmatch(r'LD H,#([0-9A-F]{2})', operation)
    if match:
        return int(match[1], 16)
    match = re.fullmatch(r'LD HL,#([0-9A-F]{4})', operation)
    if match:
        return int(match[1], 16) >> 8
    if re.fullmatch(r'LD (?:A|B|C|D|E|L|IXH|IXL|IYH|IYL|IY),.+', operation):
        return value
    if re.fullmatch(r'LD \(#[0-9A-F]{4}\),A', operation):
        return value
    if re.fullmatch(r'(?:ADD A,|SUB |AND |XOR ).+', operation):
        return value
    if operation in ('NEG', 'DEC A', 'BIT 0,(HL)', 'BIT 0,(IY+#00)'):
        return value
    raise AssertionError(('Неподдерживаемое влияние на H', operation))


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {entry['slot']: entry for entry in manifest['entries']}
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    functions_bytes = (REPORTS / 'Functions.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions = [row for row in json.loads(functions_bytes) if row['region'] == 'D3D']
    code = next(region['instructions'] for region in flow if region['name'] == 'D3D')
    by_PC = {row['address']: row for row in code}
    entry = entries[6]
    assert entry['parameter'] == 0xC000
    memory = bytearray(65536)
    memory[0xC000:0xC000 + entry['length']] = disk[entry['offset']:entry['offset'] + entry['length']]
    disassembler = decoder(memory)
    # Проверка оригинальных инструкций до применения сокращённой семантики вызовов.
    for row in code:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        # Повторное декодирование исключает расхождение текста операции с сохранёнными машинными байтами.
        assert row['slot'] == 6 and row['address'] == 0xC000 + row['offset']
        decoded = disassembler.disassemble(row['address'], row['address'] + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw
        assert decoded[0].operation == row['operation']
    helper_reads = []
    protected_code = set()
    for entry, register in HELPERS.items():
        rows = [by_PC[pc] for pc in sorted(by_PC) if entry <= pc < entry + 13]
        expected = ['SRA A', f'LD L,{register}', 'SRA L', 'SUB L', 'LD L,A',
                    f'ADD A,{register}', 'LD E,(HL)', 'LD L,A', 'LD A,(HL)', 'SUB E', 'RET']
        # Проверка полного тела, ни одна команда не меняет H или данные таблицы.
        assert [row['operation'] for row in rows] == expected
        assert sum(len(bytes.fromhex(row['hex'])) for row in rows) == 13
        protected_code.update(range(entry, entry + 13))
        helper_reads.extend(row['address'] for row in rows if row['operation'] in ('LD E,(HL)', 'LD A,(HL)'))
    caller_rows = [row for row in code if any(
        owner['name'] in CALLERS and owner['offset'] <= row['offset'] < owner['end_offset']
        for owner in functions)]
    for row in caller_rows:
        addresses = set(range(row['address'], row['address'] + len(bytes.fromhex(row['hex']))))
        # Разрешены только изменяемые байтовые константы, не влияющие на H, длину и цели переходов.
        if re.fullmatch(r'LD [ABCD],#[0-9A-F]{2}|(?:AND|ADD A,) ?#[0-9A-F]{2}', row['operation']):
            addresses.remove(max(addresses))
        protected_code.update(addresses)
    for row in caller_rows:
        write = re.fullmatch(r'LD \(#([0-9A-F]{4})\),A', row['operation'])
        if write:
            assert int(write[1], 16) not in protected_code, (row['address'], row['operation'])
    proofs, reached_calls = [], set()
    for name, expected_calls in CALLERS.items():
        owner = next(row for row in functions if row['name'] == name)
        body = {row['address']: row for row in code if owner['offset'] <= row['offset'] < owner['end_offset']}
        start = min(body)
        # Проверка всех ветвей, условия флагов не сужают множество путей.
        pending, visited, calls, exits = deque([(start, None)]), set(), {}, set()
        while pending:
            pc, value = pending.popleft()
            if (pc, value) in visited:
                continue
            visited.add((pc, value))
            row = body[pc]
            operation = row['operation']
            following = pc + len(bytes.fromhex(row['hex']))
            if operation == 'RET':
                exits.add((pc, 'RET'))
                continue
            branch = re.fullmatch(BRANCH, operation)
            successors = []
            if branch:
                kind, condition, target_hex = branch.groups()
                target = int(target_hex, 16)
                if kind == 'CALL':
                    assert condition is None and target in HELPERS
                    assert value == 0xC3, (name, pc, value)
                    calls[pc] = dict(PC=pc, target=target, H=value)
                    successors.append(following)
                else:
                    successors.append(target)
                    if condition:
                        successors.append(following)
            else:
                value = transfer_h(operation, value)
                successors.append(following)
            for target in successors:
                if target in body:
                    pending.append((target, value))
                else:
                    continuation = next(item for item in functions if item['address'] == target)
                    assert name in ('ProjectPlanarVertexGroup', 'PreparePreviewVertexProducts')
                    assert continuation['name'] == 'ProjectPreviewVertexGroup'
                    exits.add((pc, f'continuation_{target:04X}'))
        assert len(calls) == expected_calls
        reached_calls.update(calls)
        # Внешние прямые входы D3D должны вести в начало, а не обходить выбор страницы.
        incoming = []
        for row in code:
            match = re.fullmatch(BRANCH, row['operation'])
            if match and int(match[3], 16) in body and row['address'] not in body:
                assert int(match[3], 16) == start
                incoming.append(dict(PC=row['address'], operation=row['operation']))
        proofs.append(dict(function=name, path=owner['path'], entry=start,
            visited_states=len(visited), calls=list(calls.values()), incoming_direct_D3D_edges=incoming,
            exits=sorted(exits), initial_H_unknown=True))
    all_calls = {row['address'] for row in code if (match := re.fullmatch(BRANCH, row['operation']))
                 and int(match[3], 16) in HELPERS}
    assert reached_calls == all_calls and len(all_calls) == 56 and len(helper_reads) == 8
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        decoder_wrapper_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
        instruction_operations_redecoded_from_original_bytes=True,
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_D3D_instruction_positions_checked=len(code), helpers=HELPERS,
        indirect_read_PCs=sorted(helper_reads), address_domain=[0xC300, 0xC3FF],
        caller_proofs=proofs, direct_D3D_calls_proved=56,
        own_absolute_stores_preserve_proved_opcodes_control_targets_and_H_loads=True,
        all_branch_outcomes_explored=True, CPU_execution=False,
        original_opcode_control_targets_and_H_loads_and_valid_nonoverlapping_CPU_stack_required=True,
        indirect_generated_mid_instruction_or_other_region_entries_excluded=False,
        external_register_changes_or_all_self_modification_writers_proved=False,
        whole_root_table_unused_proved=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'PreviewProductReadDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('56 прямых вызовов D3D, восемь чтений с H=C3, все исходы ветвлений проверены.')
    return result


if __name__ == '__main__':
    inspect()
