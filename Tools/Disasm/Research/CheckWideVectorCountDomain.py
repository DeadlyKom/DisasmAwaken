"""Граница счётчика широких векторов для всех двухсловных зёрен.

Документация: ../../../Docs/ActionInputContextData.md#символьная-граница-для-всех-зёрен
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import ROOT


PATHS = (
    'Source/Controls/BuildSeededIndices.asm',
    'Source/Action/ClassifyCoordinateRegion.asm',
    'Source/Controls/StepWordRandom.asm',
)


def validate(parent, children):
    operations = [row['operation'] for row in parent]
    assert operations[2:11] == [
        'LD A,H', 'XOR L', 'XOR E', 'XOR D', 'AND #07', 'DEC A',
        'JP P,#DEA7', 'XOR A', "EX AF,AF'",
    ]
    assert [index for index, op in enumerate(operations) if op == "EX AF,AF'"] == [1, 10, 42]
    assert operations[:2] == ['PUSH BC', "EX AF,AF'"]
    assert operations[-3:] == ["EX AF,AF'", 'POP BC', 'RET']
    assert [op for op in operations if op.startswith(('JP ', 'JR ', 'DJNZ '))] == [
        'JP P,#DEA7', 'JR NZ,#DEBD', 'DJNZ #DEBD', 'JR NZ,#DED4',
    ]
    assert [op for op in operations if op.startswith('RET')] == ['RET']
    assert [op for op in operations if op.startswith('CALL ')] == [
        f'CALL #{rows[0]["address"]:04X}' for rows in children
    ]
    # Проверка замкнутости прямых ветвей и отсутствия скрытого вызова или изменения AF'.
    allowed = {'LD', 'EX', 'PUSH', 'POP', 'XOR', 'AND', 'OR', 'CP', 'INC', 'DEC',
               'JP', 'JR', 'DJNZ', 'CALL', 'RET', 'CPL', 'RRCA', 'RLCA', 'ADD', 'ADC'}
    for index, rows in enumerate([parent] + children):
        addresses = {row['address'] for row in rows}
        for row in rows:
            operation = row['operation']
            assert operation.split(' ', 1)[0] in allowed, operation
            if index:
                assert operation != "EX AF,AF'"
                assert not operation.startswith('CALL ')
            assert not operation.startswith('JP (')
            if match := re.fullmatch(r'(?:JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})', operation):
                assert int(match[1], 16) in addresses
    # Точное множество XOR четырёх независимых байтов, перечисление 2^32 пар не требуется.
    folded = set(range(256))
    for _ in range(3):
        folded = {left ^ right for left in folded for right in range(256)}
    assert folded == set(range(256))
    masked = {value & 7 for value in folded}
    result = set()
    for value in masked:
        decreased = (value - 1) & 255
        # JP P проверяет знак после DEC, при отрицательном результате XOR A возвращает ноль.
        result.add(decreased if decreased < 128 else 0)
    assert result == set(range(7))
    return sorted(result)


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_data = (reports / 'ControlFlow.json').read_bytes()
    function_data = (reports / 'Functions.json').read_bytes()
    flow, functions = json.loads(flow_data), json.loads(function_data)

    def body(path):
        owner = next(row for row in functions if row['path'] == path)
        rows = [row for group in flow if group['name'] == owner['region']
                for row in group['instructions'] if row['slot'] == owner['slot']
                and owner['offset'] <= row['offset'] < owner['end_offset']]
        cursor = owner['offset']
        for row in rows:
            raw = bytes.fromhex(row['hex'])
            assert row['offset'] == cursor
            offset = entries[row['slot']]['offset'] + cursor
            assert disk[offset:offset + len(raw)] == raw
            cursor += len(raw)
        assert cursor == owner['end_offset']
        return rows

    parent, *children = [body(path) for path in PATHS]
    assert list(map(len, [parent] + children)) == [45, 40, 30]
    result = validate(parent, children)
    # Проверка действительного переноса возвращённого A в операнд счётчика без промежуточной арифметики.
    builder = body('Source/Controls/BuildParameterTables.asm')
    prefix = [row['operation'] for row in builder[:5]]
    assert prefix == ['LD HL,(#9BC1)', 'LD DE,(#9BC3)', 'LD A,(#9BC5)',
                      'CALL #DE9A', 'LD (#688B),A']
    # Отрицательный контроль, изменение маски и скрытое изменение альтернативного AF отвергаются.
    changed = [dict(row) for row in parent]
    changed[6]['operation'] = 'AND #0F'
    altered_children = [[dict(row) for row in rows] for rows in children]
    altered_children[0][0]['operation'] = "EX AF,AF'"
    for candidate, callees in ((changed, children), (parent, altered_children)):
        try:
            validate(candidate, callees)
        except AssertionError:
            pass
        else:
            raise AssertionError('Не отклонён повреждённый контрольный вариант')
    report = dict(
        passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        control_flow_sha256=sha256(flow_data).hexdigest(),
        functions_sha256=sha256(function_data).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        procedure_instructions_checked=115, builder_instructions_checked=len(builder),
        seed_bits=32, all_seed_pairs_covered_by_set_derivation=True,
        independent_input_byte_values=256, folded_values=256, returned_A=result,
        count_operand=0x688B, direct_writer=0xDE1D,
        alternate_AF_preserved_between_save_and_restore=True,
        child_branches_internal_and_no_nested_calls=True,
        negative_controls_rejected=2, cpu_execution=False, assembly_executed=False,
        prerequisites=['Исходные инструкции и адреса вызовов неизменны',
                       'IRQ и повторное вмешательство в AF\' исключены',
                       'Стек доступен и не перекрывает код или состояние генератора'],
        scope='Граница результата BuildSeededIndices и непосредственно следующей записи DE1D',
        excluded=['Другие писатели 688B', 'Глобальная неиспользуемость EYE/STP',
                  'Полный игровой граф', 'Перебор CPU для всех 2^32 пар зерна'],
    )
    output = reports / 'WideVectorCountDomainVerification.json'
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, returned_A=result, procedure_instructions_checked=115,
                builder_instructions_checked=len(builder), negative_controls_rejected=2)


if __name__ == '__main__':
    print(json.dumps(check(), ensure_ascii=False))
