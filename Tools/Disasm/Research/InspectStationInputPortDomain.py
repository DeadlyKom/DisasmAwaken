"""Отсутствие OUT в графе детей ввода станционного ISR при штатной таблице направлений.

Документация: ../../../Docs/StationInterrupt.md#порты-детей-ввода-и-указателя
Документация: ../../../Docs/PointerInputs.md#граф-портовых-команд-детей-isr
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import ROOT


NAMES = ('ClearInputFlags', 'PollJoystick', 'PollKeys', 'PollMouse', 'UpdatePointer', 'CommitPointerInput')
BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]+)')


def walk(code, roots, targets):
    pending = list(roots)
    seen, calls, indirect, outputs = set(), set(), set(), []
    while pending:
        pc = pending.pop()
        if pc in seen:
            continue
        seen.add(pc)
        assert len(seen) < 5000
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if operation.split(' ', 1)[0] in {'OUT', 'OUTI', 'OUTD', 'OTIR', 'OTDR'}:
            outputs.append(dict(pc=pc, operation=operation))
        if operation == 'JP (HL)':
            assert pc == 0x66D2
            indirect.add(pc)
            pending.extend(targets)
        elif match := BRANCH.fullmatch(operation):
            mnemonic, condition, target = match.groups()
            target = int(target, 16)
            pending.append(target)
            if mnemonic == 'CALL':
                calls.add((pc, target))
            if mnemonic in ('CALL', 'DJNZ') or condition:
                pending.append(following)
        elif operation == 'RET':
            continue
        elif operation.startswith('RET '):
            pending.append(following)
        else:
            assert not operation.startswith(('RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT', 'RETI', 'RETN'))
            pending.append(following)
    assert len(seen) == 566 and not outputs
    assert indirect == {0x66D2} and len(calls) == 5
    return seen, calls


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_data = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    function_data = (ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes()
    flow, functions = json.loads(flow_data), json.loads(function_data)
    code = {row['address']: row for group in flow if group['name'] == 'Station'
            for row in group['instructions']}
    roots = {name: next(row['address'] for row in functions
                       if row['path'] == f'Source/Station/{name}.asm') for name in NAMES}
    # Проверка физической таблицы, после переноса #6322 из файлового #05CE она находится по #66EE.
    table_offset = 0x099A
    assert 0x6322 + table_offset - 0x05CE == 0x66EE
    start = entries[4]['offset'] + table_offset
    table = disk[start:start + 32]
    words = [int.from_bytes(table[index:index + 2], 'little') for index in range(0, 32, 2)]
    targets = set(words)
    assert len(targets) == 9 and all(address in code for address in targets)
    seen, calls = walk(code, roots.values(), targets)
    # Проверка всех достигнутых команд по исходным файловым смещениям, включая верхнее окно банка 0.
    for pc in seen:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert row['slot'] == 4 and disk[offset:offset + len(raw)] == raw
    setup = next(row for row in code.values() if row['operation'] == 'LD DE,#66D3'
                 and 0x6688 <= row['address'] < 0x66D2)
    after_setup = setup['address'] + len(bytes.fromhex(setup['hex']))
    assert code[after_setup]['operation'] == 'PUSH DE' and roots['CommitPointerInput'] == 0x66D3
    assert setup['address'] in seen and after_setup in seen
    # Контроль, появление OUT на достигнутом пути не может остаться незамеченным.
    changed = dict(code)
    changed[roots['ClearInputFlags']] = dict(code[roots['ClearInputFlags']], operation='OUT (C),A')
    try:
        walk(changed, roots.values(), targets)
    except AssertionError:
        pass
    else:
        raise AssertionError('Не отклонён контрольный OUT')
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        control_flow_sha256=sha256(flow_data).hexdigest(), functions_sha256=sha256(function_data).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        roots=roots, original_instructions_checked=len(seen), reached_pcs=sorted(seen),
        direct_call_sites=[dict(pc=pc, target=target) for pc, target in sorted(calls)],
        direction_table_file_offset=table_offset, direction_table_runtime_address=0x66EE,
        direction_table_sha256=sha256(table).hexdigest(), direction_handlers=words,
        indirect_jump_pc=0x66D2, synthesized_return_setup=setup['address'],
        synthesized_return=0x66D3, OUT_instructions=0,
        all_conditional_branches_and_call_continuations_followed=True,
        RET_targets_not_individually_computed=True, normal_subroutine_returns_assumed=True,
        explicit_commit_continuation_root_included=True, negative_control_rejected=True,
        prerequisites=['Банк станции 0 выбран вызывающим ISR',
                       'Исходные инструкции, таблица направлений и слова возврата сохранены',
                       'При разрешённом джойстике его выборка имеет нулевые биты 7 и 6',
                       'Соблюдены договоры геометрии указателя и допустимости владельца',
                       'IRQ/NMI и повторный вход не вмешиваются'],
        excluded=['Полный символический CPU-стек и регистровая арифметика',
                  'Входы JP (HL) при повреждённой таблице или старших битах джойстика',
                  'Доказательство непересечения всех записей RAM с кодом',
                  'Callback наведения после возврата в основной цикл'],
        CPU_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/StationInputPortDomainInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, instructions=len(seen), call_sites=len(calls), direction_handlers=len(targets),
                OUT_instructions=0, negative_control_rejected=True)


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False))
