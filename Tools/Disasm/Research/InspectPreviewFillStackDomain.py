"""Область заимствованного стека заливки D3D, без исполнения CPU.

Документация: ../../../Docs/PreviewPolygonFill.md#область-заимствованного-стека
Документация: ../../../Docs/PreviewEdgeMaskPages.md#заимствованный-стек-заливки
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import ROOT
from PreviewModelGroups import records


BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]+)')
SPAN_TARGETS = tuple(range(0xD1C0, 0xD200, 2))


def walk(code):
    pending = [(0xD4DC, ())]
    seen, writes, pointers, visited = set(), set(), set(), set()
    sites = {}
    exits = 0
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 10000
        sp = 0xFFE0 - 2 * len(stack)
        pointers.add(sp)
        if pc == 0xD27D:
            assert code[pc]['operation'] == 'LD SP,#0000' and not stack
            exits += 1
            continue
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        visited.add(pc)
        # Проверка единственного косвенного перехода, допустимые входы строки заданы отдельно.
        if operation == 'JP (HL)':
            assert pc == 0xD269
            pending.extend((target, stack) for target in SPAN_TARGETS)
            continue
        if branch := BRANCH.fullmatch(operation):
            mnemonic, condition, target = branch.groups()
            target = int(target, 16)
            if mnemonic == 'CALL':
                writes.update((sp - 2, sp - 1))
                sites.setdefault(pc, set()).update((sp - 2, sp - 1))
                pending.append((target, stack + (('return', following),)))
            else:
                pending.append((target, stack))
            if condition or mnemonic == 'DJNZ':
                pending.append((following, stack))
        elif operation.startswith('PUSH '):
            writes.update((sp - 2, sp - 1))
            sites.setdefault(pc, set()).update((sp - 2, sp - 1))
            pending.append((following, stack + (('saved', operation[5:]),)))
        elif operation.startswith('POP '):
            assert stack and stack[-1] == ('saved', operation[4:]), (pc, operation, stack)
            pending.append((following, stack[:-1]))
        elif operation == 'RET' or operation.startswith('RET '):
            assert stack and stack[-1][0] == 'return', (pc, operation, stack)
            pending.append((stack[-1][1], stack[:-1]))
            if operation != 'RET':
                pending.append((following, stack))
        else:
            # SP разрешён только как арифметический аргумент, неизвестное изменение отклоняется.
            assert 'SP' not in operation or operation in ('ADD IX,SP', 'ADD IY,SP')
            assert not operation.startswith(('RST', 'CALL', 'JP', 'JR', 'DJNZ', 'HALT', 'RETI', 'RETN'))
            pending.append((following, stack))
    assert len(seen) == 560 and exits == 1
    assert pointers == {0xFFE0, 0xFFDE, 0xFFDC, 0xFFDA}
    assert writes == set(range(0xFFDA, 0xFFE0))
    assert set(sites) == {0xD28D, 0xD28E, 0xD2BC, 0xD319, 0xD351, 0xD386, 0xD3E0}
    return dict(states=len(seen), unique_executed_pcs=len(visited), stack_values=sorted(pointers),
                write_addresses=sorted(writes), normal_restore_boundaries=exits,
                write_sites=[dict(pc=pc, operation=code[pc]['operation'], addresses=sorted(addresses))
                             for pc, addresses in sorted(sites.items())])


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_data = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    group = next(group for group in json.loads(flow_data) if group['name'] == 'D3D')
    code = {row['address']: row for row in group['instructions']}
    # Проверка всех инструкций исходного банкового контекста по физическим смещениям каталога.
    for row in group['instructions']:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    assert len(code) == 4086 and code[0xD4D9]['operation'] == 'LD SP,#FFE0'
    assert 0xD4D9 + len(bytes.fromhex(code[0xD4D9]['hex'])) == 0xD4DC
    for index, target in enumerate(SPAN_TARGETS):
        assert code[target]['operation'] == ('LD (BC),A' if index < 31 else "EX AF,AF'")
    result = walk(code)
    # Сопоставление области стековых записей с заново разобранными исходными потоками примитивов.
    data = (ROOT / 'Tools/Disasm/Extracted/Active/06_D3D.C.bin').read_bytes()
    assert data == disk[entries[6]['offset']:entries[6]['offset'] + len(data)]
    headers, roots = set(), []
    for index in range(0, 44, 2):
        model = records(data, index)
        cursor = model['terminator'] - 0xC000 + 1
        first = cursor
        for _ in range(1000):
            header = data[cursor]
            if header == 0:
                break
            count = header & 15
            assert count > 0 and cursor + count < len(data)
            headers.add(0xC000 + cursor)
            cursor += count + 1
        else:
            raise AssertionError('Не найден ограничитель потока')
        roots.append(dict(index=index, start=0xC000 + first, end_exclusive=0xC000 + cursor + 1))
    writes = set(result['write_addresses'])
    assert len(headers) == 223 and not writes.intersection(headers)
    assert not writes.intersection(range(0xC000, 0xC200))
    assert all(not writes.intersection(range(row['start'], row['end_exclusive'])) for row in roots)
    # Отрицательные контроли изменения SP и непарного POP только в копии реестра.
    for pc, operation in ((0xD28E, 'LD SP,#C000'), (0xD2BC, 'POP AF')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            walk(changed)
        except AssertionError:
            pass
        else:
            raise AssertionError('Не отклонён повреждённый контрольный вариант')
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        D3D_sha256=sha256(data).hexdigest(), control_flow_sha256=sha256(flow_data).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_instructions_checked=len(code), entry=0xD4DC, stop_before=0xD27D,
        result=result, indirect_jump_pc=0xD269, allowed_span_targets=list(SPAN_TARGETS),
        indirect_target_domain_assumed_not_derived=True, original_model_streams=roots,
        original_primitive_headers=len(headers), no_stack_overlap_with_masks_or_original_streams=True,
        negative_controls_rejected=2, CPU_executed=False, assembly_executed=False,
        prerequisites=['Исходные opcode и прямые цели переходов сохранены',
                       'Косвенный переход выбирает один из 32 допустимых входов строки',
                       'IRQ, NMI и повторный вход не вмешиваются в стек',
                       'Прочие записи не повреждают код и сохранённые слова временного стека'],
        excluded=['Доказательство геометрии и допустимости вычисленного JP (HL)',
                  'Пиксельные и иные нестековые записи', 'Обычный стек до подмены и после восстановления',
                  'Полный игровой граф и назначение дополнительных масок'])
    (ROOT / 'Tools/Disasm/Reports/PreviewFillStackDomainInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, states=result['states'], unique_executed_pcs=result['unique_executed_pcs'],
                stack_write_addresses=result['write_addresses'], original_primitive_headers=len(headers),
                negative_controls_rejected=2)


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False))
