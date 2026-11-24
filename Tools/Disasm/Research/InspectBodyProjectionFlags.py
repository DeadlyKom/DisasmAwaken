"""Граница накопителя B' в исходном локальном графе построения проекции.

Документация: ../../../Docs/ControlsBodyProjection.md
"""
from collections import deque, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
START, END = 0xCF0B, 0xD17D
BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})')


def inspect():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for region in flow if region['name'] == 'Controls'
            for row in region['instructions'] if START <= row['address'] < END}
    # Сверка непрерывного ядра с физическими дисковыми байтами исключает
    # смешивание одноимённых CPU-адресов разных банков и версий процедур.
    cursor, original = START, bytearray()
    for pc, row in sorted(code.items()):
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert pc == cursor and row['slot'] == 22
        assert disk[offset:offset+len(raw)] == raw
        original.extend(raw)
        cursor += len(raw)
    assert cursor == END and len(code) == 336
    assert [code[pc]['operation'] for pc in (START, START+1, START+4)] == [
        'EXX', 'LD BC,#0003', 'EXX']

    # Стек содержит только происхождение слов, внешний возврат, адрес CALL
    # либо данные. Все условия исследуются в обе стороны без числового фильтра.
    queue = deque([(START, 0, ('external',))])
    seen, writers, exits = set(), {}, set()
    predecessors = defaultdict(set)
    max_depth = 0
    while queue:
        pc, alternate, stack = queue.popleft()
        state = pc, alternate, stack
        if state in seen:
            continue
        assert len(seen) < 100000 and len(stack) < 12
        seen.add(state)
        max_depth = max(max_depth, len(stack))
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        outgoing = []
        if alternate:
            # Полный список допустимых команд при активном исходном B'
            # делает проверку независимой от неполного перечня писателей B.
            allowed = operation in ('EXX', 'LD BC,#0003', 'LD A,B', 'DEC C', 'INC C')
            bit = re.fullmatch(r'SET ([0-3]),B', operation)
            transfer = BRANCH.fullmatch(operation)
            allowed |= bool(bit or transfer and transfer[1] != 'DJNZ')
            assert allowed, (hex(pc), operation)
            if operation == 'LD BC,#0003' or bit:
                writers[pc] = row
        if operation == 'EXX':
            alternate ^= 1
        if operation.startswith('PUSH '):
            stack += ('data',)
        elif operation.startswith('POP '):
            assert stack
            stack = stack[:-1]
        assert not re.match(r'(?:LD|INC|DEC) SP(?:,|$)|EX \(SP\)', operation)
        assert not operation.startswith(('RST ', 'HALT', 'RETN', 'RETI'))
        branch = BRANCH.fullmatch(operation)
        if branch:
            kind, condition, target = branch.groups()
            target = int(target, 16)
            outgoing.append((target, alternate, stack+(following,) if kind == 'CALL' else stack))
            if condition or kind == 'DJNZ':
                outgoing.append((following, alternate, stack))
        elif operation.startswith('RET'):
            assert re.fullmatch(r'RET(?: (?:C|NC|Z|NZ|M|P|PE|PO))?', operation)
            assert stack and stack[-1] != 'data', (hex(pc), stack)
            if stack[-1] == 'external':
                exits.add((pc, alternate))
            else:
                outgoing.append((stack[-1], alternate, stack[:-1]))
            if operation != 'RET':
                outgoing.append((following, alternate, stack))
        else:
            # Косвенный переход нельзя ошибочно принять за последовательное
            # исполнение, неподдержанный способ управления завершает проверку.
            assert not operation.startswith(('JP ', 'JR ', 'CALL ', 'DJNZ '))
            outgoing.append((following, alternate, stack))
        for target in outgoing:
            assert target[0] in code
            predecessors[target[0]].add(pc)
            queue.append(target)

    assert {pc for pc, _, _ in seen} == set(code)
    assert exits == {(0xD0C2, 0), (0xD155, 0)}
    stores = []
    for pc, row in sorted(code.items()):
        if row['operation'] != 'LD (#D17F),A':
            continue
        prefix = [code[address] for address in (pc-3, pc-2, pc-1, pc)]
        assert [item['operation'] for item in prefix] == ['EXX', 'LD A,B', 'EXX', 'LD (#D17F),A']
        assert all(predecessors[address] == {address-1} for address in (pc-2, pc-1, pc))
        assert all(alternate == 1 for address, alternate, _ in seen if address == pc-2)
        stores.append(dict(PC=pc, prefix=prefix, unique_sequential_value_source=True))
    assert [row['PC'] for row in stores] == [0xCF6B, 0xD045]
    assert len(writers) == 9 and max_depth == 4
    return dict(passed=True, method='conservative_local_CFG_register_bank_and_shadow_stack_analysis',
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_kernel_sha256=sha256(original).hexdigest(), original_kernel_bytes=len(original),
        original_instructions_checked=len(code), abstract_states=len(seen),
        ordinary_entry=START, end_exclusive=END, maximum_shadow_stack_words=max_depth,
        external_returns=[dict(PC=pc, register_bank=bank) for pc, bank in sorted(exits)],
        alternate_B_writers=[writers[pc] for pc in sorted(writers)], Flags_stores=stores,
        written_Flags_allowed_mask=0x0F, upper_bits_zero_at_both_direct_stores=True,
        all_conditional_branches_explored_without_numeric_feasibility_filter=True,
        ordinary_entry_and_immutable_code_and_nonoverlapping_stack_required=True,
        interrupt_or_external_register_interference_excluded=True,
        unwritten_Flags_on_early_reject_may_retain_previous_bits=True,
        other_entrypoints_or_external_writers_exhausted=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/BodyProjectionFlagsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(f"{result['original_instructions_checked']} original instructions, "
          f"{result['abstract_states']} abstract states, both Flags stores restricted to mask 0F")
