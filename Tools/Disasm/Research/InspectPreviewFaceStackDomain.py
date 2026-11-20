"""Символьная область стека ориентации грани и обоих вызовов умножителя.

Документация: ../../../Docs/PreviewFaceMath.md#символьная-область-стековых-записей
Документация: ../../../Docs/PreviewEdgeMaskPages.md#стек-ориентации-грани
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import ROOT


BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]+)')


def walk(code):
    pending = [(0xDFA6, (('return', 0x3FFF),))]
    seen, writes, exits = set(), set(), set()
    sites, exchanges, visited = {}, {}, set()
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 10000
        offset = 2 - 2 * len(stack)
        if pc == 0x3FFF:
            assert not stack
            exits.add(offset)
            continue
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        visited.add(pc)
        if branch := BRANCH.fullmatch(operation):
            mnemonic, condition, target = branch.groups()
            target = int(target, 16)
            if mnemonic == 'CALL':
                writes.update((offset - 2, offset - 1))
                sites.setdefault(pc, set()).update((offset - 2, offset - 1))
                pending.append((target, stack + (('return', following),)))
            else:
                pending.append((target, stack))
            if condition or mnemonic == 'DJNZ':
                pending.append((following, stack))
        elif operation.startswith('PUSH '):
            writes.update((offset - 2, offset - 1))
            sites.setdefault(pc, set()).update((offset - 2, offset - 1))
            pending.append((following, stack + (('data', 0),)))
        elif operation.startswith('POP '):
            # Пары могут меняться при переносе аргументов, снимаются данные, а не адрес возврата.
            assert stack and stack[-1][0] == 'data', (pc, operation, stack)
            pending.append((following, stack[:-1]))
        elif operation == 'EX (SP),HL':
            assert stack and stack[-1][0] == 'data'
            writes.update((offset, offset + 1))
            sites.setdefault(pc, set()).update((offset, offset + 1))
            exchanges.setdefault(pc, set()).update((offset, offset + 1))
            pending.append((following, stack))
        elif operation == 'RET' or operation.startswith('RET '):
            assert stack and stack[-1][0] == 'return', (pc, operation, stack)
            pending.append((stack[-1][1], stack[:-1]))
            if operation != 'RET':
                pending.append((following, stack))
        else:
            # Неучтённые команды SP и косвенное управление не объявляются нейтральными.
            assert 'SP' not in operation
            assert not operation.startswith(('RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT', 'RETI', 'RETN'))
            pending.append((following, stack))
    assert len(seen) == 583 and writes == set(range(-12, 0)) and exits == {2}
    assert exchanges == {0xDFFA: {-6, -5}}
    assert len(sites) == 10
    return dict(states=len(seen), unique_executed_pcs=len(visited),
                write_offsets_from_entry_SP=sorted(writes), exit_SP_offsets=sorted(exits),
                write_sites=[dict(pc=pc, operation=code[pc]['operation'], offsets=sorted(offsets))
                             for pc, offsets in sorted(sites.items())],
                EX_SP_HL_offsets=sorted(exchanges[0xDFFA]))


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_data = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    group = next(group for group in json.loads(flow_data) if group['name'] == 'D3D')
    code = {row['address']: row for row in group['instructions']}
    # Проверка физического кода контекста, из которого берутся обе процедуры.
    for row in group['instructions']:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    assert len(code) == 4086
    result = walk(code)
    # Достаточное условие, все рабочие слова и внешний возврат находятся в фиксированной RAM.
    first, last = 0x400C, 0xBFFE
    for entry_sp in range(first, last + 1):
        addresses = {(entry_sp + offset) & 65535 for offset in result['write_offsets_from_entry_SP']}
        assert min(addresses) >= 0x4000 and max(addresses) < 0xC000
        assert 0x4000 <= entry_sp < entry_sp + 1 < 0xC000
    # Отрицательные контроли, возврат вместо данных и неизвестная подмена SP.
    for pc, operation in ((0xDFA6, 'RET'), (0xDFFA, 'LD SP,#C000')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            walk(changed)
        except AssertionError:
            pass
        else:
            raise AssertionError('Не отклонён повреждённый контрольный вариант')
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        control_flow_sha256=sha256(flow_data).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_instructions_checked=len(code), entry=0xDFA6, result=result,
        sufficient_fixed_RAM_entry_SP_interval=[first, last],
        sufficient_interval_values_checked=last - first + 1,
        sufficient_interval_prevents_stack_writes_in_bank_window=True,
        negative_controls_rejected=2, CPU_executed=False, assembly_executed=False,
        prerequisites=['Исходные команды и цели переходов сохранены',
                       'Стек не перекрывает код, заголовок грани и читаемые координаты',
                       'IRQ, NMI и другие писатели не повреждают слова стека'],
        scope='Смещения стековых записей от входного S, оба вызова MultiplyPreviewSignedWords',
        excluded=['Доказательство фактического S во всех вызывающих путях',
                  'Значения результатов арифметики и стековых данных',
                  'Глобальная недостижимость дополнительных режимов масок'])
    (ROOT / 'Tools/Disasm/Reports/PreviewFaceStackDomainInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, states=result['states'], unique_executed_pcs=result['unique_executed_pcs'],
                write_offsets=result['write_offsets_from_entry_SP'],
                EX_SP_HL_offsets=result['EX_SP_HL_offsets'], negative_controls_rejected=2)


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False))
