"""Защита выбранного ключа при очистке popup и подавление события после удаления.

Документация: ../../../Docs/ActiveItem.md#выбранный-ключ-при-очистке-popup-перед-диспетчеризацией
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
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    code = next(group['instructions'] for group in json.loads(flow_bytes) if group['name'] == 'Station')
    for row in code:
        raw = bytes.fromhex(row['hex'])
        start = entry['offset'] + row['offset']
        assert row['slot'] == 4 and disk[start:start + len(raw)] == raw
    by_pc = {row['address']: row for row in code}

    def body(name):
        owner = next(row for row in functions if row['region'] == 'Station' and row['name'] == name)
        return owner, [row for row in code if owner['offset'] <= row['offset'] < owner['end_offset']]

    def operations(name):
        return [row['operation'] for row in body(name)[1]]

    basis_bytes = (reports / 'PanelCallbackKeyPreservationInspection.json').read_bytes()
    basis = json.loads(basis_bytes)
    producer = Path(__file__).parent / 'InspectPanelCallbackKeyPreservation.py'
    assert basis['passed'] and basis['producer_sha256'] == sha256(producer.read_bytes()).hexdigest()
    assert basis['original_disk_sha256'] == manifest['sha256']
    assert basis['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert basis['functions_sha256'] == sha256(functions_bytes).hexdigest()
    assert basis['source_map_sha256'] == sha256((reports / 'SourceMap.json').read_bytes()).hexdigest()
    assert basis['helper_instruction_rows']['GetItemField'] == body('GetItemField')[1]
    expected = '''LD HL,(#9CA6) | INC HL | LD B,(HL) | DEC B | RET Z | INC B | DEC HL | LD C,(HL)
INC BC | LD A,(BC) | INC BC | LD E,A | LD A,(BC) | LD D,A | PUSH HL | LD HL,#FFF0
XOR A | SBC HL,DE | JR Z,#9E40 | LD L,E | LD H,D | CALL #9EEB | LD A,(HL) | AND #E0
CP #20 | POP HL | INC HL | INC HL | JP NZ,#9E22 | CALL #C873 | JP #9E1F'''
    assert operations('RemoveOtherPopups') == [text.strip() for text in re.split(r'[|\n]', expected) if text.strip()]
    assert operations('GetItemFlags') == ['LD A,#04']
    flags_owner, flags_rows = body('GetItemFlags')
    assert flags_rows[-1]['address'] + len(bytes.fromhex(flags_rows[-1]['hex'])) == body('GetItemField')[0]['address']
    assert operations('RemoveItemDraw') == ['PUSH IX', 'PUSH HL', 'PUSH DE', 'PUSH BC', 'LD IX,(#9CA6)',
        'LD L,(IX+#00)', 'LD A,(IX+#01)', 'DEC A', 'JR Z,#CB4C', 'INC A', 'LD H,A',
        'INC HL', 'LD A,(HL)', 'INC HL', 'LD H,(HL)', 'LD L,A', 'INC IX', 'INC IX',
        'OR A', 'SBC HL,DE', 'JR NZ,#CB25', 'PUSH IX', 'POP DE', 'LD H,D', 'LD L,E',
        'DEC DE', 'DEC DE', 'LD BC,#0080', 'LDIR', 'XOR A', 'INC A', 'POP BC', 'POP DE', 'POP HL', 'POP IX', 'RET']
    assert operations('DropItemDraw') == ['CALL #CB1C', 'RET Z', 'XOR A', 'LD (#9A82),A', 'RET']
    assert body('RemoveItemDraw')[0]['address'] == 0xCB1C
    assert body('DropItemDraw')[0]['address'] == 0xC873
    selected_prefix = {
        0x9DD9: 'DEC H', 0x9DDA: 'LD D,H', 0x9DDB: 'LD E,L', 0x9DDC: 'LD (#9E31),HL',
        0x9DDF: 'PUSH HL', 0x9DE0: 'PUSH DE', 0x9DE1: 'CALL #9E1F',
        0x9DE4: 'POP DE', 0x9DE5: 'POP HL', 0x9DE6: 'LD A,(#9A82)',
        0x9DE9: 'OR A', 0x9DEA: 'JR Z,#9E0A', 0x9E0A: 'POP AF', 0x9E0B: 'RET'}
    assert all(by_pc[pc]['operation'] == op for pc, op in selected_prefix.items())
    skip_load = next(row for row in body('RemoveOtherPopups')[1] if row['operation'] == 'LD HL,#FFF0')
    assert skip_load['address'] + 1 == 0x9E31
    gate = {0x9DEC: 'XOR A', 0x9DED: 'CALL #9EED', 0x9DF0: 'PUSH HL', 0x9DF1: 'POP IX',
        0x9DF3: 'INC HL', 0x9DF4: 'INC HL', 0x9DF5: 'INC HL', 0x9DF6: 'INC HL',
        0x9DF7: 'LD A,(HL)', 0x9DF8: 'LD (#CA20),A', 0x9DFB: 'INC HL', 0x9DFC: 'INC HL',
        0x9DFD: 'LD A,(HL)', 0x9DFE: 'INC HL', 0x9DFF: 'LD H,(HL)', 0x9E00: 'LD L,A',
        0x9E01: 'INC HL', 0x9E02: 'INC HL', 0x9E03: 'INC HL', 0x9E04: 'POP AF',
        0x9E05: 'DEC A', 0x9E06: 'LD (#9839),A', 0x9E09: 'JP (HL)'}
    assert all(by_pc[pc]['operation'] == op for pc, op in gate.items())
    # Разбор локального фильтра, выбранный индекс обходит чтение Flags и оставляет A=0.
    assert (0 & 0xE0) != 0x20
    eligible_flags = [value for value in range(256) if value & 0xE0 == 0x20]
    assert eligible_flags == list(range(0x20, 0x40))
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), conditional_list_basis_sha256=sha256(basis_bytes).hexdigest(),
        original_Station_instructions_checked=len(code), SkippedIndex_operand=0x9E31,
        selected_index_store_PC=0x9DDC, dispatcher_cleanup_call_PC=0x9DE1,
        selected_prefix_rows=[by_pc[pc] for pc in sorted(selected_prefix)],
        event_dispatch_gate_rows=[by_pc[pc] for pc in sorted(gate)],
        helper_rows={name: body(name)[1] for name in ('RemoveOtherPopups', 'GetItemFlags', 'RemoveItemDraw', 'DropItemDraw')},
        group_mask=0xE0, deleted_group=0x20, eligible_Flags_values=eligible_flags,
        deletion_condition='current_key != SkippedIndex and (Flags & E0) == 20',
        selected_key_Flags_not_read=True, selected_key_forced_group_value=0,
        conditional_postcondition=dict(initial_unique_original_list_bound=46,
            remaining_keys='entry order filtered by key == SkippedIndex or (Flags & E0) != 20',
            selected_key_preserved_if_present=True, maximum_deletions_with_selected_present=45,
            every_deletion_strictly_reduces_length=True, no_callback_invoked=True,
            event_suppressed_after_any_deletion=True, selected_HL_and_DE_restored=True),
        assumptions=['Уникальный список исходных рисователей по F3DE, целостные индексы 0..45 и ограничитель',
            'SkippedIndex равен выбранному ключу, Flags и индексные слова не меняются внешним кодом',
            'На входе банк 0, код и стек целостны, стек не пересекает данные и хвост сдвига',
            'IRQ либо не доставляются, либо сохраняют эти рамки, страницы и данные',
            'Между очисткой и проверкой диспетчера никто не меняет EventEnabled'],
        owner_map_key_provenance_or_global_UI_list_invariant_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'PopupSelectedKeyPreservationInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Очистка popup: выбранный ключ защищён, удаление подавляет событие до следующей перестройки.')
    return result


if __name__ == '__main__':
    inspect()
