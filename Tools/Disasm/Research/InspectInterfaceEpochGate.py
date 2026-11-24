"""Прямые писатели готовности интерфейса и порядок обновления карты.

Документация: ../../../Docs/CellMap.md#готовность-интерфейса-и-порядок-перестроения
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
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_raw)
    pattern = re.compile(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)$')
    stores = []
    checked = 0
    # Проверка физических байтов и поиск всех абсолютных LD, перекрывающих готовность.
    for group in flow:
        for i, row in enumerate(group['instructions']):
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            checked += 1
            match = pattern.fullmatch(row['operation'])
            if match:
                address = int(match[1], 16)
                width = 1 if match[2] == 'A' else 2
                if address <= 0x9A82 < address + width:
                    stores.append(dict(region=group['name'], row=row,
                        preceding_rows=group['instructions'][max(0, i - 2):i], width=width))
    expected = {0x9AA1, 0x9C96, 0x9E16, 0xC878, 0xCA05, 0xCBAA, 0xCC31}
    assert len(stores) == 7
    assert all(item['region'] == 'Station' and item['width'] == 1 for item in stores)
    assert {item['row']['address'] for item in stores} == expected
    for item in stores:
        before = [row['operation'] for row in item['preceding_rows']]
        assert before[-1] == ('LD A,#01' if item['row']['address'] == 0x9C96 else 'XOR A') or (
            item['row']['address'] in (0x9AA1, 0x9E16) and before[0] == 'XOR A')
    code = {row['address']: row for group in flow if group['name'] == 'Station'
            for row in group['instructions']}
    order = {0x9C77: 'LD A,(#9E78)', 0x9C7A: 'OR A', 0x9C7B: 'RET NZ',
        0x9C94: 'LD A,#01', 0x9C96: 'LD (#9A82),A',
        0x9C99: 'CALL #9EC4', 0x9C9C: 'CALL #9ED7',
        0x9A81: 'LD A,#00', 0x9A83: 'AND A', 0x9A84: 'CALL Z,#9C77',
        0x9A87: 'HALT', 0x9A88: 'CALL #9A58', 0x9A8F: 'CALL #9A58',
        0x9DE6: 'LD A,(#9A82)', 0x9DE9: 'OR A', 0x9DEA: 'JR Z,#9E0A'}
    assert all(code[pc]['operation'] == operation for pc, operation in order.items())
    result = dict(passed=True, method='physical_instruction_census_and_control_order',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        original_instructions_checked=checked, direct_absolute_store_candidates=stores,
        selected_order_rows=[code[pc] for pc in sorted(order)],
        sole_literal_one_direct_store_PC=0x9C96,
        literal_one_precedes_map_and_index_clear=True,
        active_item_can_skip_rebuild=True,
        callbacks_execute_after_frame_rebuild_check=True,
        dispatcher_rechecks_after_popup_cleanup=True,
        indirect_block_stack_alias_writes_excluded=False,
        original_mutable_store_operands_invariant_proved=False,
        EventEnabled_nonzero_implies_fresh_owner_map_proved=False,
        global_UI_invariant_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)
    (reports / 'InterfaceEpochGateInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Сверено 7 прямых писателей, единственная запись 1 предшествует очистке карты и пар.')
    return result


if __name__ == '__main__':
    inspect()
