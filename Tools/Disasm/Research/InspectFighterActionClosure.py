"""Замыкание кодов действий по исходным правилам, BAR и запросу разворота.

Документация: ../../../Docs/FighterAssets.md#замыкание-исходных-запросов-и-источник-actionflags
"""
from collections import Counter, deque
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, compare_source
from FighterAssetData import ROOT, original, decode
from InspectRenderHeaderAbsoluteAccesses import absolute_operand


def inspect_flag_addresses(memory, instructions):
    """Сверяет обращения к рабочему байту флагов в исходном коде ENGINE."""
    fixed = {0x485F, 0x48B2}
    aliases = fixed | {address + 0x8000 for address in fixed}
    base_sites, fixed_accesses, indexed_flag_sites = [], [], []
    cross_record_offsets = {-0x36, 0x70}
    for pc, operation in instructions:
        operand = absolute_operand(memory[pc:pc + 4])
        if operand is not None and operand[0] in ('read', 'write'):
            mode, address, width = operand
            if any((address + offset) & 0xFFFF in aliases for offset in range(width)):
                fixed_accesses.append(dict(PC=pc, operation=operation, mode=mode))
        if match := re.fullmatch(r'LD(I[XY]),#([0-9A-F]{4})', operation):
            base = int(match[2], 16)
            targets = [address for address in sorted(aliases) if -128 <= address - base <= 127]
            if targets:
                base_sites.append(dict(PC=pc, register=match[1], base=base, offsets=[a - base for a in targets]))
        for match in re.finditer(r'\(I([XY])([+-])#([0-9A-F]{2})\)', operation):
            offset = int(match[3], 16) * (-1 if match[2] == '-' else 1)
            offset = ((offset + 128) & 0xFF) - 128
            assert offset not in cross_record_offsets
            if offset == 0x1D:
                indexed_flag_sites.append(dict(PC=pc, operation=operation))
    assert not fixed_accesses
    assert len(base_sites) == 18 and all(row['register'] == 'IX' for row in base_sites)
    assert {row['base'] for row in base_sites} == {0x4842, 0x4895}
    assert indexed_flag_sites == [
        dict(PC=0x4218, operation='BIT#6,(IX+#1D)'), dict(PC=0x42E2, operation='LD(IX+#1D),A')]
    return dict(instructions_checked=len(instructions), fixed_addresses=sorted(fixed),
                upper_numeric_aliases=sorted(aliases - fixed), absolute_accesses=fixed_accesses,
                literal_index_bases=base_sites, cross_record_offsets_absent=sorted(cross_record_offsets),
                indexed_flag_sites=indexed_flag_sites, computed_graphics_or_other_indirect_accesses_excluded=False)


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == 655360 and sha256(disk).hexdigest() == manifest['sha256']
    raw = disk[DISK_OFFSET:DISK_OFFSET + PHYSICAL_SIZE]
    instructions = []
    assert compare_source(raw, instructions_out=instructions) == (1325, 653)
    bar, banks = original()
    # Проверка происхождения всех данных перед разбором указателей BAR.
    for slot, data in [(39, bar)] + [(40 + i, data) for i, data in enumerate(banks)]:
        entry = next(row for row in manifest['entries'] if row['slot'] == slot)
        assert data == disk[entry['offset']:entry['offset'] + entry['length']]
    pointers, groups, _, _ = decode(bar, banks)
    assert len(pointers) == 36
    by_offset = {group['offset']: group for group in groups}
    memory = bytes(0x4000) + raw
    flag_addresses = inspect_flag_addresses(memory, instructions)
    original_flags = {group['offset']: bar[group['offset'] + 1] for group in groups}
    assert Counter(original_flags.values()) == {0: 32, 0x40: 5}
    assert set(original_flags) - set(pointers) == {0x04DC}
    assert original_flags[0x04DC] == 0
    repeat_offsets = [offset for offset, flags in original_flags.items() if flags & 0x40]
    assert repeat_offsets == [0x00D8, 0x015A, 0x02F2, 0x048A, 0x04BC]
    word = lambda address: int.from_bytes(memory[address:address + 2], 'little')
    edges, block_counts, groups_out = [], {}, []
    keyboard_edges = set()
    domain_counts = Counter()
    # Поиск первого совпадения, более позднее правило не создаёт ребро при перекрытии.
    for action, offset in enumerate(pointers):
        address = word(0x44DE + 2 * action)
        count = memory[address]
        rules = [tuple(memory[address + 1 + 5 * i:address + 6 + 5 * i]) for i in range(count)]
        assert all(len(rule) == 5 and rule[-1] < 36 for rule in rules)
        block_counts[address] = count
        witnesses = {}
        for primary in range(256):
            for extra in range(256):
                match = next(((index, target) for index, (pm, pv, em, ev, target) in enumerate(rules)
                              if primary & pm == pv and extra & em == ev), (None, action))
                index, target = match
                domain_counts['all_byte_pairs'] += 1
                witnesses.setdefault((target, index), (primary, extra))
                if primary < 32 and extra < 16:
                    domain_counts['keyboard_bit_pairs'] += 1
                    keyboard_edges.add((action, target))
        for (target, index), (primary, extra) in sorted(witnesses.items(), key=lambda row: row[0][0]):
            edges.append(dict(source=action, target=target, kind='first_matching_rule' if index is not None else 'no_match',
                              rule_index=index, primary=primary, effective_extra=extra))
        group = by_offset[offset]
        flags, repeat, next_action = bar[offset + 1:offset + 4]
        assert flags in (0, 64)
        assert repeat < group['count'] if flags & 64 else next_action < 36
        edges.append(dict(source=action, target=action if flags & 64 else next_action,
                          kind='group_end_repeat' if flags & 64 else 'group_end_next'))
        if action in (0, 1, 2, 4, 9, 11):
            edges.append(dict(source=action, target=34, kind='immediate_turn_request'))
        groups_out.append(dict(action=action, BAR_offset=offset, frames=group['count'],
                               flags=flags, repeat_index=repeat, next_action=next_action))
    assert len(block_counts) == 11 and sum(block_counts.values()) == 46
    assert all(0 <= edge['target'] < 36 for edge in edges)
    # Построение верхней оценки достижимости, независимые рёбра не доказывают один игровой маршрут.
    adjacency = {action: set() for action in range(36)}
    for edge in edges:
        adjacency[edge['source']].add(edge['target'])
    def closure(graph):
        reached, queue = {0}, deque([0])
        while queue:
            for target in graph[queue.popleft()]:
                if target not in reached:
                    reached.add(target)
                    queue.append(target)
        return reached

    reached = closure(adjacency)
    keyboard_adjacency = {action: set() for action in range(36)}
    for edge in edges:
        pair = edge['source'], edge['target']
        if edge['kind'] not in ('first_matching_rule', 'no_match') or pair in keyboard_edges:
            keyboard_adjacency[pair[0]].add(pair[1])
    keyboard_reached = closure(keyboard_adjacency)
    source_paths = ['Source/ArchiveEngine/SelectFighterAction.asm',
                    'Source/ArchiveEngine/AdvanceFighterStep.asm',
                    'Source/ArchiveEngine/RequestFighterTurn.asm',
                    'Source/ArchiveEngine/ApplyFighterAction.asm']
    return dict(passed=True, method='original_tables_first_match_and_action_graph_without_CPU_execution',
        original_disk_sha256=sha256(disk).hexdigest(), ENGINE_sha256=sha256(raw).hexdigest(),
        BAR_sha256=sha256(bar).hexdigest(), producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in source_paths},
        input_pairs=dict(domain_counts), physical_rule_blocks=len(block_counts), physical_rules=sum(block_counts.values()),
        groups=groups_out, edges=edges, reachable_action_overapproximation=sorted(reached),
        keyboard_reachable_action_overapproximation=sorted(keyboard_reached),
        keyboard_and_all_byte_graphs_equal=keyboard_adjacency == adjacency,
        outside_overapproximation=sorted(set(range(36)) - reached),
        loaded_flags_values=sorted({row['flags'] for row in groups_out}),
        flag_address_inventory=flag_addresses,
        physical_BAR_flag_counts=dict(sorted(Counter(original_flags.values()).items())),
        physical_BAR_repeat_group_offsets=repeat_offsets,
        BAR_group_without_table_pointer=dict(offset=0x04DC, flags=original_flags[0x04DC]),
        closure_requires_original_rules_BAR_and_valid_bases=True,
        arbitrary_extra_has_a_previous_extra_witness=True,
        edge_witnesses_are_local_not_whole_game_paths=True,
        raster_writes_DOS_IRQ_and_code_corruption_invariant_proved=False,
        unknown_flag_roles_resolved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/FighterActionClosureInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('passed', 'input_pairs',
        'loaded_flags_values', 'reachable_action_overapproximation', 'outside_overapproximation')}))
