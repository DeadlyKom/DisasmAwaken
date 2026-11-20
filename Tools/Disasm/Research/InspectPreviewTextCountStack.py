"""Стек счётчика описаний с исходным сухим маршрутом глифа.

Документация: ../../../Docs/PreviewDescriptions.md#стек-подсчёта-описаний
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from InspectPreviewClipArithmeticStackDomains import BRANCH, walk


def dry_route(code, entry, restore_sites):
    pending = [(entry, (), False)]
    seen, kernel_states, exits = set(), set(), set()
    while pending:
        pc, calls, dry = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 20000
        if pc == 0x3FFF:
            assert not calls and not dry
            exits.add(pc)
            continue
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if pc == 0xAD43:
            assert op == 'LD (#AED6),DE'
            dry = True
        elif pc in restore_sites:
            dry = False
        if pc == 0xAED5:
            assert dry and op == 'JP #B514'
            kernel_states.add(dry)
        if branch := BRANCH.fullmatch(op):
            mnemonic, condition, target = branch.groups()
            if mnemonic == 'CALL':
                pending.append((int(target, 16), calls + (following,), dry))
            else:
                pending.append((int(target, 16), calls, dry))
            if condition or mnemonic == 'DJNZ':
                pending.append((following, calls, dry))
        elif op == 'RET' or op.startswith('RET '):
            if calls:
                pending.append((calls[-1], calls[:-1], dry))
            else:
                pending.append((0x3FFF, calls, dry))
            if op != 'RET':
                pending.append((following, calls, dry))
        else:
            pending.append((following, calls, dry))
    assert exits and kernel_states == {True}
    return dict(abstract_states=len(seen), kernel_reached_only_with_dry_prefix=True,
                prefix_restored_on_all_returning_paths=True)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    function = next(row for row in functions if row['region'] == 'D3D' and row['name'] == 'CountPreviewTextRows')
    code = {}
    for group in json.loads(flow_bytes):
        for row in group['instructions']:
            if group['name'] != 'Station' and not (group['name'] == 'D3D' and function['offset'] <= row['offset'] < function['end_offset']):
                continue
            assert row['address'] not in code
            code[row['address']] = row
    original_prefix = bytes.fromhex(code[0xAED5]['hex']) + bytes.fromhex(code[0xAED6]['hex']) + bytes.fromhex(code[0xAED7]['hex'])[:1]
    assert original_prefix == bytes.fromhex('684826')
    assert [code[pc]['operation'] for pc in (0xAD3B, 0xAD3D, 0xAD40, 0xAD43)] == [
        'LD A,#C3', 'LD (#AED5),A', 'LD DE,#B514', 'LD (#AED6),DE']
    # Сухой JP задаётся исходными писателями, исходники игры и образ не меняются.
    patched = dict(code)
    patched[0xAED5] = dict(code[0xAED5], operation='JP #B514', hex='c314b5')
    proof = walk(patched, function['address'])
    assert proof['write_offsets_from_entry_SP'] == list(range(-24, 0))
    assert proof['exit_SP_offsets'] == [2]
    visited = set(proof['visited'])
    # Проверка дисковых байтов именно всех достигнутых исходных команд, включая заменяемый префикс.
    checked = visited | {0xAED6, 0xAED7}
    for pc in checked:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        start = allocations[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    restore_sites = {pc for pc in visited if pc != 0xAD3D and code[pc]['operation'] == 'LD (#AED5),A'}
    assert len(restore_sites) == 1
    # До установки пары адреса вызовов нет, поэтому частично записанный JP не исполняется.
    assert code[0xAD3D]['operation'] == 'LD (#AED5),A' and code[0xAD40]['operation'] == 'LD DE,#B514'
    phases = dry_route(patched, function['address'], restore_sites)
    # Все прямые записи в три байта префикса принадлежат установке и восстановлению.
    prefix_stores = {pc for pc in visited if code[pc]['operation'].startswith(('LD (#AED5),', 'LD (#AED6),', 'LD (#AED7),'))}
    assert len(prefix_stores) == 4 and {0xAD3D, 0xAD43}.issubset(prefix_stores)
    first, last = 0x4018, 0xBFFE
    for stack in range(first, last + 1):
        assert 0x4000 <= stack - 24 and stack + 1 < 0xC000
    # Отрицательные контроли проверяют отсутствие обычного SP и обязательную установку сухого режима.
    for pc, operation, mode in ((function['address'], 'LD SP,#C000', 'stack'),
                                (0xAD43, 'NOP', 'phase')):
        changed = dict(patched)
        changed[pc] = dict(patched[pc], operation=operation)
        try:
            if mode == 'stack':
                walk(changed, function['address'])
            else:
                # Удаление установки пары не должно быть принято как включение сухого маршрута.
                dry_route(changed, function['address'], restore_sites)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc))
    parent_bytes = (reports / 'PreviewFrameStackInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    covered = {pc for pc in visited if function['address'] <= pc < 0xE13C and patched[pc]['operation'].startswith(('PUSH ', 'CALL '))}
    assert covered == {0xE135, 0xE138}
    pending = set(parent['pending_stack_sites'])
    assert covered.issubset(pending)
    names = [dict(name=row['name'], entry=row['address'], source=row['path']) for row in functions
             if row['region'] in ('Station', 'D3D') and row['address'] in visited]
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        stack_helper_sha256=sha256((Path(__file__).parent / 'InspectPreviewClipArithmeticStackDomains.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_instructions_physically_checked=len(checked), result=proof, dry_route=phases,
        reached_functions=names, runtime_prefix_address=0xAED5, runtime_prefix_hex='c314b5',
        prefix_writer_sites=sorted(prefix_stores), sufficient_fixed_RAM_entry_SP_interval=[first, last],
        negative_controls_rejected=2, parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        newly_covered_stack_sites=sorted(covered), newly_covered_stack_site_count=2,
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 2,
        pending_stack_sites=sorted(pending - covered), pending_local_domains=len(pending - covered),
        assumptions=['Исходные команды сохранены кроме штатной замены трёх байтов префикса глифа',
            'Косвенные и стековые записи не повреждают команды, активные слова стека и необходимые данные',
            'IRQ/NMI и внешние писатели не вмешиваются, действуют договоры текстовых помощников'],
        termination_proved=False, text_progress_proved=False, input_SP_from_callers_proved=False,
        stack_paths_include_both_conditions=True, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 330 and result['pending_local_domains'] == 10
    (reports / 'PreviewTextCountStackInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, ordinary_depth=24, instructions=len(checked),
                         covered_conditionally=330, pending_local_domains=10)))


if __name__ == '__main__':
    inspect()
