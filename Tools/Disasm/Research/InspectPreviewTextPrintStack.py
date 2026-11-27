"""Стек печати описаний, сухой и пиксельный маршруты исходного глифа.

Документация: ../../../Docs/PreviewDescriptions.md#стек-печати-описаний
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT
from InspectPreviewClipArithmeticStackDomains import BRANCH


def walk(code, entry, routes):
    pending = [(entry, (('return', 0x3FFF),))]
    seen, visited, writes, exits = set(), set(), set(), set()
    sites = {}
    while pending:
        pc, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 100000
        offset = 2 - 2 * len(stack)
        if pc == 0x3FFF:
            assert not stack
            exits.add(offset)
            continue
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        visited.add(pc)
        if pc == 0xAF09:
            assert op == 'JP #0000'
            pending.extend((target, stack) for target in routes)
        elif pc == 0xAED5:
            # Объединение двух штатных режимов, без утверждения достижимости каждой их комбинации.
            assert op == 'LD L,B'
            pending.append((0xB514, stack))
            pending.append((following, stack))
        elif branch := BRANCH.fullmatch(op):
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
        elif op.startswith('PUSH '):
            writes.update((offset - 2, offset - 1))
            sites.setdefault(pc, set()).update((offset - 2, offset - 1))
            pending.append((following, stack + (('data', 0),)))
        elif op.startswith('POP '):
            assert stack and stack[-1][0] == 'data', (pc, op, stack)
            pending.append((following, stack[:-1]))
        elif op == 'RET' or op.startswith('RET '):
            assert stack and stack[-1][0] == 'return', (pc, op, stack)
            pending.append((stack[-1][1], stack[:-1]))
            if op != 'RET':
                pending.append((following, stack))
        else:
            assert 'SP' not in op
            assert not op.startswith(('RST', 'JP', 'JR', 'CALL', 'DJNZ', 'HALT', 'RETI', 'RETN'))
            pending.append((following, stack))
    assert exits == {2} and writes
    return dict(abstract_states=len(seen), visited=sorted(visited),
        write_offsets_from_entry_SP=sorted(writes), exit_SP_offsets=sorted(exits),
        write_sites=[dict(PC=pc, operation=code[pc]['operation'], offsets=sorted(value))
                     for pc, value in sorted(sites.items())])


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    # Проверка точной дельты реестра, добавленные RET станции не изменяют D3D и прежние инструкции.
    from StationLegacyReturnPublication import inspect_delta
    publication = inspect_delta()
    accepted_flow_hashes = {sha256(flow_bytes).hexdigest(), publication['previous_control_flow_sha256']}
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    function = next(row for row in functions if row['region'] == 'D3D' and row['name'] == 'PrintPreviewTextRows')
    code = {row['address']: row for group in json.loads(flow_bytes) for row in group['instructions']
            if group['name'] == 'Station' or (group['name'] == 'D3D' and function['offset'] <= row['offset'] < function['end_offset'])}
    inputs = {}
    def read(name):
        raw = (reports / (name + '.json')).read_bytes()
        value = json.loads(raw)
        assert value['passed'] and value['control_flow_sha256'] in accepted_flow_hashes
        inputs[name + '.json'] = sha256(raw).hexdigest()
        return value
    pixel = read('GlyphPixelWriteDomainInspection')
    setup = read('GlyphSetupWriteDomainInspection')
    assert pixel['physical_routes'] == 128 and setup['own_stack_bytes_below_entry_SP'] == 14
    # Чтение всех 128 физических пар маршрутов, нулевое неиспользуемое второе слово не является целью.
    start = allocations[4]['offset'] + 0x3200
    table = disk[start:start + 512]
    assert len(table) == 512
    routes = {int.from_bytes(table[index:index + 2], 'little') for index in range(0, 512, 2)} - {0}
    assert routes and all(target in code for target in routes)
    glyph = walk(code, 0xAE8D, routes)
    assert glyph['write_offsets_from_entry_SP'] == list(range(-14, 0))
    assert len(glyph['write_sites']) == 7
    proof = walk(code, function['address'], routes)
    assert proof['write_offsets_from_entry_SP'] == list(range(-26, 0))
    visited = set(proof['visited']) | set(glyph['visited'])
    for pc in visited:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        base = allocations[row['slot']]['offset'] + row['offset']
        assert disk[base:base + len(raw)] == raw
    # Проверка исходных писателей двух разрешённых состояний префикса и операнда маршрута.
    assert code[0xAD3B]['operation'] == 'LD A,#C3'
    assert code[0xAD40]['operation'] == 'LD DE,#B514'
    assert code[0xAD3D]['operation'] == 'LD (#AED5),A'
    assert code[0xAD43]['operation'] == 'LD (#AED6),DE'
    first, last = 0x401A, 0xBFFE
    for stack in range(first, last + 1):
        assert 0x4000 <= stack - 26 and stack + 1 < 0xC000
    # Проверка отказа при добавлении неизвестной смены SP либо потере одного слова кадра глифа.
    for pc, op in ((function['address'], 'LD SP,#C000'), (0xAE95, 'NOP')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=op)
        try:
            walk(changed, function['address'], routes)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc))
    parent_bytes = (reports / 'PreviewTextCountStackInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] in accepted_flow_hashes
    own = {pc for pc in visited if function['address'] <= pc < 0xE171}
    covered = {pc for pc in own if code[pc]['operation'].startswith(('PUSH ', 'CALL '))}
    assert covered == {0xE154, 0xE166, 0xE16D}
    pending = set(parent['pending_stack_sites'])
    assert covered.issubset(pending)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        original_instructions_physically_checked=len(visited), result=proof, glyph_result=glyph,
        route_table_file_offset=0x3200, route_table_sha256=sha256(table).hexdigest(),
        route_targets=sorted(routes), reused_report_sha256=inputs,
        dry_and_pixel_modes_overapproximated=True, sufficient_fixed_RAM_entry_SP_interval=[first, last],
        negative_controls_rejected=2, parent_coverage_report_sha256=sha256(parent_bytes).hexdigest(),
        newly_covered_stack_sites=sorted(covered), newly_covered_stack_site_count=3,
        covered_conditionally_in_combined_registry=parent['covered_conditionally_in_combined_registry'] + 3,
        pending_stack_sites=sorted(pending - covered), pending_local_domains=len(pending - covered),
        assumptions=['Исходные таблицы ULA и маршрутов сохранны, действуют предусловия DrawGlyph и настройки окна',
            'Префикс глифа имеет исходное состояние либо штатный сухой JP ReturnGlyph',
            'Изменяемый Dispatch получает только допустимые ненулевые цели исходной таблицы',
            'Код, рабочие данные и активные слова стека не повреждаются пикселями и другими записями',
            'IRQ/NMI, повторный вход и внешние писатели не вмешиваются'],
        legacy_return_publication=publication,
        termination_proved=False, numerical_deepest_path_reachability_proved=False,
        input_SP_from_callers_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    assert result['covered_conditionally_in_combined_registry'] == 333 and result['pending_local_domains'] == 7
    (reports / 'PreviewTextPrintStackInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, ordinary_depth=26, glyph_depth=14, instructions=len(visited),
                         covered_conditionally=333, pending_local_domains=7)))


if __name__ == '__main__':
    inspect()
