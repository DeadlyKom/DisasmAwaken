"""Страничная база двух IX-писателей связанной очереди рисования.

Документация: ../../../Docs/ActionWideVectorState.md#ix-связей-очереди-рисования
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from VerifySources import structure_symbols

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
    owner = next(row for row in json.loads(function_bytes)
                 if row['region'] == 'Action' and row['name'] == 'InsertRenderQueue')
    census_bytes = (reports / 'WideTargetIndexedStoresInspection.json').read_bytes()
    census = json.loads(census_bytes)
    assert census['passed'] and census['original_disk_sha256'] == manifest['sha256']
    assert census['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert census['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetIndexedStores.py').read_bytes()).hexdigest()
    structures = structure_symbols()
    assert structures['FACTIONRENDERNODE'] == 14 and structures['FACTIONRENDERNODE.NEXT'] == 0
    pc = owner['address']
    stop = pc + owner['end_offset'] - owner['offset']
    graph = {}
    while pc < stop:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        graph[pc] = row
        pc += len(raw)
    assert pc == stop == 0xE4A6
    sites = [row for row in census['sites'] if row['source'] == owner['path']]
    assert len(sites) == 2
    assert all(row['index_register'] == 'IX' and row['signed_displacement'] == 0 for row in sites)
    assert {row['PC'] for row in sites} == {0xE469, 0xE481}
    stores = {row['PC'] for row in sites}
    pending = [(0xE40F, None)]
    seen = set()
    qualified = set()
    exits = set()
    # Высокий байт входного IX неизвестен, присваивания IXL не меняют установленную страницу.
    while pending:
        pc, page = pending.pop()
        if pc in (0xE0E2, 0xE4A6):
            exits.add(pc)
            continue
        if (pc, page) in seen:
            continue
        seen.add((pc, page))
        row = graph[pc]
        op = row['operation']
        if pc in stores:
            assert page == 0x8F, (pc, 'Не доказана страница предшественника')
            qualified.add(pc)
        if op == 'LD IXH,#8F':
            assert pc == 0xE41E
            page = 0x8F
        elif op == 'LD IXL,A':
            assert pc in (0xE421, 0xE447)
        else:
            assert not op.startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX', 'EX (SP),IX', 'CALL ', 'RST ', 'RET'))
        branch = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            pending.append((int(branch[2], 16), page))
            if branch[1] is None:
                continue
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ '))
        pending.append((pc + len(bytes.fromhex(row['hex'])), page))
    assert qualified == stores and exits == {0xE0E2, 0xE4A6}
    targets = set(census['fixed_and_upper_alias_targets'])
    for low in range(256):
        assert 0x8F00 + low not in targets
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(function_bytes).hexdigest(), indexed_census_sha256=sha256(census_bytes).hexdigest(),
        structures_sha256=sha256((ROOT / 'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
        structure_parser_sha256=sha256((ROOT / 'Tools/Disasm/VerifySources.py').read_bytes()).hexdigest(),
        checked_original_instructions=len(graph), CFG_states=len(seen),
        root=0xE40F, qualified_sites=sites, count=2, field='FActionRenderNode.Next',
        enclosing_destination_interval=[0x8F00, 0x8FFF], fixed_physical_bank=2,
        all_low_byte_values_checked=256, exits=sorted(exits),
        empty_path_input_IX_not_assumed_valid=True,
        valid_link_stride_or_acyclic_queue_required_for_page_invariant=False,
        assumptions=['Normal InsertRenderQueue entry and original instruction layout',
                     'Page immediate E420 remains 8F, Head and FreeOffset immediates may vary',
                     'No IRQ/reentrant IX corruption or overwrite of executing code'],
        payload_HL_or_SP_stores_covered=False, queue_validity_or_termination_proved=False,
        other_render_node_fields_classified=False, arbitrary_internal_entries_covered=False,
        global_WideTargetIndex_domain_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetRenderQueueIXBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Render queue: two IX Next writers remain in page 8F for all low-byte values')
