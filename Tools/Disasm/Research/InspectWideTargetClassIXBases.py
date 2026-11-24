"""Замкнутая группа настройки классов 00..09 и сохранение IX создаваемой записи.

Документация: ../../../Docs/ActionWideVectorState.md#ix-настроек-class00class09
"""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']}
    function_bytes = (reports / 'Functions.json').read_bytes()
    functions = [row for row in json.loads(function_bytes) if row['region'] == 'Action']
    by_name = {row['name']: row for row in functions}
    census_bytes = (reports / 'WideTargetIndexedStoresInspection.json').read_bytes()
    census = json.loads(census_bytes)
    spawn_bytes = (reports / 'WideTargetSpawnIXBasesInspection.json').read_bytes()
    spawn = json.loads(spawn_bytes)
    for report, producer in ((census, 'InspectWideTargetIndexedStores.py'), (spawn, 'InspectWideTargetSpawnIXBases.py')):
        assert report['passed'] and report['original_disk_sha256'] == manifest['sha256']
        assert report['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
        assert report['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research' / producer).read_bytes()).hexdigest()
    assert spawn['functions_sha256'] == sha256(function_bytes).hexdigest()
    checked = set()

    def verify(pc):
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        checked.add(pc)
        return row

    def body(name):
        owner = by_name[name]
        pc = owner['address']
        stop = pc + owner['end_offset'] - owner['offset']
        result = {}
        while pc < stop:
            row = verify(pc)
            result[pc] = row
            pc += len(bytes.fromhex(row['hex']))
        assert pc == stop
        return result

    # Проверка выровненного выхода создания, последний писатель непосредственно предшествует передаче в диспетчер.
    assert any(row['PC'] == 0x7E97 for row in spawn['qualified_sites'])
    assert verify(0x7E97)['operation'] == 'LD (IX+#25),A'
    assert verify(0x7E9A)['operation'] == 'JP #64DF'
    assert not any('#7E9A' in row['operation'] for row in code.values())
    assert spawn['external_exit'] == 0x64DF and spawn['normal_roots'] == [0x7B58, 0x7859]
    dispatcher = body('DispatchRecordClass')
    assert [row['operation'] for row in dispatcher.values()] == [
        'LD A,(IX+#12)', 'SLA A', 'LD L,A', 'LD H,#00', 'LD BC,#64F0',
        'ADD HL,BC', 'LD A,(HL)', 'INC HL', 'LD H,(HL)', 'LD L,A', 'JP (HL)']
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    table = next(row for row in json.loads(source_map_bytes) if row['path'] == 'Source/Action/Data/ClassHandlers.asm')
    assert (table['slot'], table['origin'], table['length']) == (17, 0x64F0, 52)
    table_start = entries[17]['offset'] + table['offset']
    raw_table = disk[table_start:table_start + table['length']]
    roots = []
    pending_names = []
    for value in range(10):
        name = f'ConfigureClass{value}Link'
        entry = by_name[name]['address']
        assert int.from_bytes(raw_table[2 * value:2 * value + 2], 'little') == entry
        assert all(((full * 2) & 255) == value * 2 for full in (value, value | 128))
        roots.append(dict(ClassCode=value, full_byte_aliases=[value, value | 128],
            table_address=0x64F0 + value * 2, entry=entry, function=name))
        pending_names.append(name)

    def owner_name(pc):
        row = code[pc]
        owners = [item for item in functions if item['slot'] == row['slot']
                  and item['offset'] <= row['offset'] < item['end_offset']]
        assert len(owners) == 1, (pc, owners)
        return owners[0]['name']

    # Построение замыкания всех прямых вызовов, переходов и последовательных продолжений.
    graph = {}
    loaded = set()
    while pending_names:
        name = pending_names.pop()
        if name in loaded:
            continue
        loaded.add(name)
        rows = body(name)
        graph.update(rows)
        for pc, row in rows.items():
            op = row['operation']
            assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX')), (name, pc, op)
            call = re.fullmatch(r'CALL (?:(?:\w+),)?#([0-9A-F]{4})', op)
            if call:
                pending_names.append(owner_name(int(call[1], 16)))
            branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', op)
            if branch:
                pending_names.append(owner_name(int(branch[2], 16)))
            else:
                assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RST '))
            if op != 'RET' and not (branch and branch[1] is None and not op.startswith('DJNZ ')):
                pending_names.append(owner_name(pc + len(bytes.fromhex(row['hex']))))
    paths = {by_name[name]['path'] for name in loaded}
    sites = [row for row in census['sites'] if row['index_register'] == 'IX' and row['source'] in paths]
    assert len(sites) == 27
    # Проверка достижимости позиций в статическом графе, без доказательства выполнимости всех условий флагов.
    pending = [root['entry'] for root in roots]
    reached = set()
    while pending:
        pc = pending.pop()
        if pc in reached:
            continue
        reached.add(pc)
        row = graph[pc]
        op = row['operation']
        call = re.fullmatch(r'CALL (?:(?:\w+),)?#([0-9A-F]{4})', op)
        if call:
            pending.append(int(call[1], 16))
        branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            pending.append(int(branch[2], 16))
        if op != 'RET' and not (branch and branch[1] is None and not op.startswith('DJNZ ')):
            pending.append(pc + len(bytes.fromhex(row['hex'])))
    assert all(row['PC'] in reached for row in sites)
    targets = set(census['fixed_and_upper_alias_targets'])
    for base in range(0, 65536, 64):
        assert not targets.intersection((base + row['signed_displacement']) & 65535 for row in sites)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(function_bytes).hexdigest(), indexed_census_sha256=sha256(census_bytes).hexdigest(),
        spawn_IX_report_sha256=sha256(spawn_bytes).hexdigest(), source_map_sha256=sha256(source_map_bytes).hexdigest(),
        table_bytes_sha256=sha256(raw_table).hexdigest(), table_physical_file_offset=table['offset'],
        table_CPU_address=0x64F0, table_size=52, roots=roots,
        preserving_IX_functions=sorted(loaded), original_instructions_checked=len(checked),
        closed_instruction_positions=len(graph), statically_reached_positions=len(reached),
        qualified_sites=sites, count=27, candidate_aligned_base_values=1024,
        full_IX_value_preserved_by_closed_group=True, branch_conditions_overapproximated=True,
        assumptions=['Aligned incoming record IX from the verified spawning exit, original class table/code and Action bank 0',
                     'Normal call/return protocol, intact code and saved return words, no stack/record overlap',
                     'No IRQ, reentrancy or unregistered modification of executing instructions'],
        all_class_code_writers_or_other_class_slots_covered=False,
        arbitrary_internal_entries_or_corrupted_table_targets_covered=False,
        global_WideTargetIndex_domain_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetClassIXBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Class00..09:', result['count'], 'IX stores,', len(result['preserving_IX_functions']),
          'functions in the original closed group')
