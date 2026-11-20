"""Статическое распространение зависимости от входного E через корень карты.

Документация: ../../../Docs/MapMath.md#зависимость-корня-от-входного-e
"""
from collections import deque
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
REGISTERS = 'ABCDEHLF'
PAIRS = {'BC': 'BC', 'DE': 'DE', 'HL': 'HL', 'AF': 'AF'}
EXPECTED = (
    'PUSH BC', 'PUSH DE', 'PUSH HL', 'PUSH AF', 'LD A,D', 'CALL #E65D',
    'LD H,D', 'LD L,E', 'POP AF', 'CALL #E65D', 'SBC HL,DE', 'LD B,#80',
    'XOR A', 'LD (#DFB6),HL', 'LD HL,(#DFB6)', 'ADD A,B', 'CALL #E65D',
    'SBC HL,DE', 'JR NC,#E576', 'SUB B', 'SRL B', 'JR NC,#E56A',
    'POP HL', 'POP DE', 'POP BC', 'RET',
    'PUSH HL', 'LD H,#E9', 'LD L,A', 'LD E,(HL)', 'INC H', 'LD D,(HL)',
    'POP HL', 'RET')


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {r['slot']: r for r in manifest['entries']}
    code = {r['address']: r for g in flow if g['name'] == 'Map' for r in g['instructions']
            if 0xE554 <= r['address'] < 0xE57E or 0xE65D <= r['address'] < 0xE666}
    assert tuple(code[p]['operation'] for p in sorted(code)) == EXPECTED
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw

    # Отметка всей зависимости от входного E, остальные входные данные независимы.
    initial = tuple(int(r == 'E') for r in REGISTERS)
    pending = deque([(0xE554, initial, (), (0, 0))])
    seen, reached, branch_sites, exits, dependent_stack_offsets = set(), set(), set(), set(), set()
    while pending:
        state = pending.popleft()
        if state in seen:
            continue
        seen.add(state)
        pc, mask, stack, target = state
        reached.add(pc)
        registers = dict(zip(REGISTERS, mask))
        operation = code[pc]['operation']
        following = pc + len(bytes.fromhex(code[pc]['hex']))
        successors = [following]

        # Перенос зависимостей стековых байтов с отдельными рамками CALL.
        if operation.startswith('PUSH '):
            high, low = PAIRS[operation[5:]]
            values = (registers[low], registers[high])
            for index, value in enumerate(values):
                if value:
                    dependent_stack_offsets.add(-2 * (len(stack) + 1) + index)
            stack += ((None, *values),)
        elif operation.startswith('POP '):
            assert stack and stack[-1][0] is None
            high, low = PAIRS[operation[4:]]
            _, registers[low], registers[high] = stack[-1]
            stack = stack[:-1]
        elif operation == 'CALL #E65D':
            stack += ((following, 0, 0),)
            successors = [0xE65D]
        elif operation == 'RET':
            if stack:
                assert stack[-1][0] is not None
                successors = [stack[-1][0]]
                stack = stack[:-1]
            else:
                exits.add((tuple(registers[r] for r in REGISTERS), target))
                successors = []
        elif operation == 'LD (#DFB6),HL':
            target = (registers['L'], registers['H'])
            assert target == (0, 0)
        elif operation == 'LD HL,(#DFB6)':
            registers['L'], registers['H'] = target
        elif operation in ('LD E,(HL)', 'LD D,(HL)'):
            # Таблица неизменна, адрес чтения не должен зависеть от входного E.
            assert not (registers['H'] or registers['L'])
            registers[operation[3]] = 0
        elif operation.startswith('LD '):
            destination, source = operation[3:].split(',')
            assert destination in REGISTERS
            registers[destination] = 0 if source.startswith('#') else registers[source]
        elif operation == 'XOR A':
            registers['A'] = registers['F'] = 0
        elif operation == 'SBC HL,DE':
            dependency = any(registers[r] for r in 'HLDEF')
            registers['H'] = registers['L'] = registers['F'] = int(dependency)
        elif operation in ('ADD A,B', 'SUB B'):
            registers['A'] = registers['F'] = int(registers['A'] or registers['B'])
        elif operation == 'SRL B':
            registers['F'] = registers['B']
        elif operation == 'INC H':
            # Консервативное объединение старого Carry и зависимости от H.
            registers['F'] = int(registers['F'] or registers['H'])
        elif operation.startswith('JR NC,'):
            assert not registers['F'], (pc, 'Условие зависит от входного E')
            branch_sites.add(pc)
            successors = [following, int(operation.split('#')[1], 16)]
        else:
            raise AssertionError((pc, operation))
        for next_pc in successors:
            pending.append((next_pc, tuple(registers[r] for r in REGISTERS), stack, target))

    # Проверка обоих исходов каждой ветви до неподвижной точки зависимостей.
    assert reached == set(code)
    assert branch_sites == {0xE573, 0xE578}
    assert exits == {(initial, (0, 0))}
    assert dependent_stack_offsets == {-4}
    report = dict(passed=True, method='finite_boolean_input_E_dependency_fixed_point',
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=len(code), abstract_states=len(seen),
        both_branch_outcomes_checked=sorted(branch_sites),
        all_input_E_bits_tracked=True, final_dependent_registers=['E'],
        dependent_temporary_stack_byte_offsets=sorted(dependent_stack_offsets),
        root_result_depends_on_input_E=False, branch_conditions_depend_on_input_E=False,
        table_addresses_depend_on_input_E=False, SqrtTarget_depends_on_input_E=False,
        assumptions=['IRQ не вмешиваются', 'исходные инструкции и таблица квадратов неизменны',
            'CPU-стек не перекрывает инструкции, таблицу квадратов и SqrtTarget',
            'SqrtTarget не перекрывает инструкции и таблицу квадратов',
            'остальные входные регистры и память независимы от выбранного входного E'],
        arithmetic_values_proved_here=False, full_caller_dependency_graph_complete=False,
        global_quadrant_high_bit_purpose_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    (reports / 'ArcRootQuadrantDependencyInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('passed', 'original_instructions_checked',
        'abstract_states', 'final_dependent_registers')}, ensure_ascii=False))


if __name__ == '__main__':
    inspect()
