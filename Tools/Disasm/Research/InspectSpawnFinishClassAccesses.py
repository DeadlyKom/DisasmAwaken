"""ReadHeader и два класса альтернативного создателя, области данных и стек.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#завершающий-хвост-и-классы-случайного-создателя
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT
from InspectPreviewClipArithmeticStackDomains import walk


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']}
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = [row for row in json.loads(functions_bytes) if row['region'] == 'Action']
    map_bytes = (reports / 'SourceMap.json').read_bytes()
    table = next(row for row in json.loads(map_bytes) if row['path'] == 'Source/Action/Data/ClassHandlers.asm')
    assert table['origin'] == 0x64F0 and table['slot'] == 17
    base = allocations[17]['offset'] + table['offset']
    raw_table = disk[base:base + table['length']]
    targets = {kind: int.from_bytes(raw_table[2 * kind:2 * kind + 2], 'little') for kind in (0, 6)}
    assert targets == {0: 0x660E, 6: 0x657F}
    assert code[0x64EF]['operation'] == 'JP (HL)'
    # Числовые рёбра графа соответствуют исходной таблице, дисковые байты и исходники не заменяются.
    proofs, visited = {}, set()
    for kind, target in targets.items():
        graph = dict(code)
        graph[0x64EF] = dict(code[0x64EF], operation=f'JP #{target:04X}')
        proof = walk(graph, 0x7E89)
        assert proof['write_offsets_from_entry_SP'] == list(range(-8, 0))
        assert proof['exit_SP_offsets'] == [2]
        proofs[kind] = proof
        visited.update(proof['visited'])
    for pc in visited:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        start = allocations[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
        assert 'IX' not in row['operation'] or '(IX+' in row['operation']
    reused = {}
    def read(name):
        raw = (reports / (name + '.json')).read_bytes()
        value = json.loads(raw)
        assert value['passed'] and value['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
        reused[name + '.json'] = sha256(raw).hexdigest()
        return value
    helpers = read('SpawnRandomHelperAccessDomainsInspection')
    effect = read('SpawnSmallEffectAccessDomainsInspection')
    own = read('SpawnRandomOwnAccessDomainsInspection')
    gate = read('SpawnAlternateGateAccessDomainsInspection')
    # Сохранённая модель и штатные два писателя задают только классы 0 и 6.
    assert code[0x7A67]['operation'] == 'LD (IX+#12),#00'
    assert code[0x79C3]['operation'] == 'LD A,#06' and code[0x79C7]['operation'] == 'LD A,#00'
    assert code[0x79C9]['operation'] == 'LD (#7A6A),A'
    fixed_reads, fixed_writes, indexed_sites = set(), set(), []
    for pc in sorted(visited):
        op = code[pc]['operation']
        if match := re.fullmatch(r'LD (.*),\((IX|IY)\+#([0-9A-F]{2})\)', op):
            register, offset = match[2], int(match[3], 16)
            assert offset < 64
            # Чтения маркера включены с запасом, это верхняя область, не утверждение достижимости каждого байта.
            addresses = {0xA100 + 64 * index + offset for index in range(25 if register == 'IX' else 26)}
            fixed_reads.update(addresses)
            indexed_sites.append(dict(PC=pc, register=register, offset=offset, access='read'))
        elif match := re.fullmatch(r'LD \((IX|IY)\+#([0-9A-F]{2})\),.*', op):
            register, offset = match[1], int(match[2], 16)
            assert register == 'IX' and offset < 64
            fixed_writes.update(0xA100 + 64 * index + offset for index in range(25))
            indexed_sites.append(dict(PC=pc, register=register, offset=offset, access='write'))
        elif '(' in op:
            assert op in ('LD A,(HL)', 'LD H,(HL)', 'LD C,(HL)', 'LD B,(HL)',
                          'LD (HL),A', 'LD (HL),D', 'LD (HL),E', 'JP (HL)', 'OUT (C),A')
            assert pc in {0x64EB, 0x64ED, 0x64EF, 0xAACF, 0xAAD1, 0xAAD8, 0xAADA,
                          0xAB1F, 0xEC08, 0xEC0A, 0xEC0C, 0xEC4B, 0xEC4D, 0xEC4F}
    fixed_reads.update(0x64F0 + 2 * kind + offset for kind in targets for offset in (0, 1))
    for row in helpers['model_header_reads']:
        fixed_reads.update(row['fixed_pointer_bytes'])
        assert row['bank'] == 4 and all(address >= 0xC000 for address in row['header_bytes'])
    # Общему ядру вновь задаются только непосредственные адреса двух состояний.
    streams = []
    for name in ('NextRandomWord0', 'NextRandomWord10'):
        owner = next(row for row in functions if row['name'] == name)
        body = sorted((row for row in code.values() if owner['offset'] <= row['offset'] < owner['end_offset']), key=lambda row: row['address'])
        operations = [row['operation'] for row in body]
        assert operations[0] == 'EXX' and operations[2] == 'JP #EC08'
        match = re.fullmatch(r'LD HL,#([0-9A-F]{4})', operations[1])
        assert match
        state = list(range(int(match[1], 16), int(match[1], 16) + 3))
        streams.append(dict(name=name, state_addresses=state))
        fixed_reads.update(state)
        fixed_writes.update(state)
    ends = set(gate['original_template_low_end_addresses'])
    assert not ends & (fixed_reads | fixed_writes)
    # Проверка чувствительности символьного стека к неизвестному SP и неверному снятию данных.
    graph = dict(code)
    graph[0x64EF] = dict(code[0x64EF], operation='JP #657F')
    for pc, op in ((0x7E89, 'LD SP,#C000'), (0x657F, 'POP HL')):
        assert pc in visited
        changed = dict(graph)
        changed[pc] = dict(code[pc], operation=op)
        try:
            walk(changed, 0x7E89)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc))
    reached = [row['name'] for row in functions if any(row['offset'] <= code[pc]['offset'] < row['end_offset'] for pc in visited)]
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        stack_helper_sha256=sha256((Path(__file__).parent / 'InspectPreviewClipArithmeticStackDomains.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        source_map_sha256=sha256(map_bytes).hexdigest(), original_instructions_checked=len(visited),
        class_targets=targets, class_stack_proofs=proofs, reached_functions=reached,
        fixed_data_read_upper_domain=sorted(fixed_reads), fixed_data_write_upper_domain=sorted(fixed_writes),
        indexed_sites=indexed_sites, random_states=streams, reused_report_sha256=reused,
        IX_preserved=True, template_low_bytes_excluded_from_nonstack_data_accesses=True,
        negative_controls_rejected=2,
        assumptions=['IX указывает одну из 25 записей, ClassCode равен 0 либо 6 и таблица класса сохранна',
            'ModelOffset сохраняется из BuildRandom, ModelBias равен 00 либо 20, исходная таблица OBJECT3D сохранна',
            'Итераторы начинают перед A100 с шагом 64 и встречают сохранный маркер A740 до выхода за пул',
            'Стек не перекрывает таблицу и данные, 7FFD разблокирован, IRQ/NMI и внешние писатели не вмешиваются'],
        iterator_bounds_preconditions_globally_proved=False, global_low_byte_unusedness_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnFinishClassAccessDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, instructions=len(visited), classes=list(targets), ordinary_stack_depth=8,
                         reached_functions=len(reached))))


if __name__ == '__main__':
    inspect()
