"""Банковый эффект BuildRandom, его данные и настоящий возвратный хвост.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#банковый-малый-эффект-случайного-создателя
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT
from InspectPreviewClipArithmeticStackDomains import BRANCH


def stack_walk(code):
    pending = [(0x6CEF, (('return', 0x3FFF),))]
    seen, visited, offsets, exits = set(), set(), set(), set()
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 2000
        if pc == 0x3FFF:
            assert not stack
            exits.add(2)
            continue
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        offset = 2 - 2 * len(stack)
        visited.add(pc)
        if pc == 0x6CFE:
            assert op == 'PUSH DE' and code[0x6CFB]['operation'] == 'LD DE,#6D00'
            offsets.update((offset - 2, offset - 1))
            pending.append((following, stack + (('return', 0x6D00),)))
        elif op == 'JP (HL)':
            assert pc == 0x6CFF
            pending.append((0xEC00, stack))
        elif branch := BRANCH.fullmatch(op):
            mnemonic, condition, target = branch.groups()
            if mnemonic == 'CALL':
                offsets.update((offset - 2, offset - 1))
                pending.append((int(target, 16), stack + (('return', following),)))
            else:
                pending.append((int(target, 16), stack))
            if condition or mnemonic == 'DJNZ':
                pending.append((following, stack))
        elif op.startswith('PUSH '):
            assert op == 'PUSH BC'
            offsets.update((offset - 2, offset - 1))
            pending.append((following, stack + (('data', 0),)))
        elif op == 'POP BC':
            assert stack[-1][0] == 'data'
            pending.append((following, stack[:-1]))
        elif op == 'RET' or op.startswith('RET '):
            assert stack[-1][0] == 'return'
            pending.append((stack[-1][1], stack[:-1]))
            if op != 'RET':
                pending.append((following, stack))
        else:
            assert 'SP' not in op and not op.startswith(('RST', 'JP', 'JR', 'CALL', 'POP', 'HALT'))
            pending.append((following, stack))
    assert visited == set(code) and exits == {2} and offsets == {-4, -3, -2, -1}
    return dict(visited=sorted(visited), abstract_states=len(seen), normal_write_offsets=sorted(offsets),
                exit_SP_delta=2, real_callback_return_tail=0x6D00)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    keys = {('Action', 'DispatchBank3Callback'), ('Action', 'RestoreRuntimePage'),
            ('Action', 'SelectMemoryPage'), ('Voxel', 'CreateSmallEffect'),
            ('Voxel', 'ConfigureSmallEffect'), ('Voxel', 'AllocateEffect')}
    code, bodies = {}, {}
    for region, name in sorted(keys):
        function = next(row for row in functions if row['region'] == region and row['name'] == name)
        body = [row for group in flow if group['name'] == region for row in group['instructions']
                if function['offset'] <= row['offset'] < function['end_offset']]
        bodies[name] = body
        for row in body:
            raw = bytes.fromhex(row['hex'])
            start = allocations[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            assert row['address'] not in code and 'IX' not in row['operation']
            code[row['address']] = row
    # Проверка реального вызывающего входа, селектор сохраняет HL до косвенного JP.
    caller = {row['address']: row for group in flow if group['name'] == 'Action'
              for row in group['instructions'] if 0x7A1A <= row['address'] < 0x7A23}
    assert [caller[pc]['operation'] for pc in sorted(caller)] == ['LD A,#1A', 'EXX', 'LD HL,#EC00', 'CALL #6CEF']
    for row in caller.values():
        raw = bytes.fromhex(row['hex'])
        start = allocations[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    assert [row['operation'] for row in bodies['SelectMemoryPage']] == [
        'PUSH BC', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']
    assert code[0x6CF1]['operation'] == 'LD A,#13'
    assert code[0x6CF7]['operation'] == 'LD IY,#A783'
    assert code[0x6D00]['operation'] == 'LD A,#10'
    proof = stack_walk(code)
    allocator = bodies['AllocateEffect']
    assert [row['operation'] for row in allocator[:6]] == [
        'LD BC,#0012', 'ADD IY,BC', 'LD A,(IY+#07)', 'AND A', 'RET M', 'JR NZ,#EC36']
    indexed_writes = {int(match[1], 16) for row in allocator
                      if (match := re.fullmatch(r'LD \(IY\+#([0-9A-F]{2})\),.*', row['operation']))}
    assert indexed_writes == set(range(18))
    assert [row['operation'] for row in allocator if '(' in row['operation'] and not row['operation'].startswith('LD (IY+')] == ['LD A,(IY+#07)']
    direct_writes = set()
    for body in (bodies['CreateSmallEffect'], bodies['ConfigureSmallEffect']):
        for row in body:
            if '(' in row['operation']:
                match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),A', row['operation'])
                assert match
                direct_writes.add(int(match[1], 16))
    assert direct_writes == {0xEC5A, 0xEC6C, 0xEC79, 0xEC7D}
    # Исходные восемь записей и отдельный отрицательный State ограничителя находятся в фиксированной RAM.
    slots = [0xA795 + 18 * index for index in range(8)]
    end_state = 0xA795 + 18 * 8 + 7
    assert end_state == 0xA82C
    assert disk[allocations[17]['offset'] + end_state - 0x6000] == 0xFF
    state_reads = [slot + 7 for slot in slots] + [end_state]
    effect_writes = {slot + offset for slot in slots for offset in indexed_writes}
    assert effect_writes == set(range(0xA795, 0xA825))
    gate_bytes = (reports / 'SpawnAlternateGateAccessDomainsInspection.json').read_bytes()
    gate = json.loads(gate_bytes)
    assert gate['passed']
    assert not set(gate['original_template_low_end_addresses']) & (set(state_reads) | effect_writes | direct_writes)
    # Проверка обязательного возвратного слова и сохранения стековой рамки селектора.
    for pc, op in ((0x6CFE, 'NOP'), (0xAB1B, 'NOP')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=op)
        try:
            stack_walk(changed)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_instructions_checked=len(code) + len(caller), stack_result=proof,
        IX_preserved=True, input_page_required_unlocked=True, page_sequence=[0x13, 0x10],
        effect_state_reads=state_reads, fixed_effect_write_addresses=sorted(effect_writes),
        bank3_operand_write_addresses=sorted(direct_writes), gate_report_sha256=sha256(gate_bytes).hexdigest(),
        negative_controls_rejected=2, target_HL_proved_from_caller=True,
        template_low_bytes_excluded_from_nonstack_data_accesses=True,
        assumptions=['Маркер State по A82C остаётся отрицательным, восемь записей имеют шаг 18',
            'Исходные команды сохранны кроме штатных значений операндов эффекта, стек не перекрывает таблицу и данные',
            '7FFD разблокирован, банк 3 содержит исходный VOXAL, IRQ/NMI и повторный вход не вмешиваются'],
        finish_spawn_tail_included=False, global_low_byte_unusedness_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnSmallEffectAccessDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, instructions=result['original_instructions_checked'], IX_preserved=True,
                         ordinary_stack_depth=4, effect_slots=8)))


if __name__ == '__main__':
    inspect()
