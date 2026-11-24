"""Условное сохранение ключей семью callback открытия исходных групп панелей.

Документация: ../../../Docs/ActiveItem.md#условное-сохранение-ключей-семью-callback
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
    map_bytes = (reports / 'SourceMap.json').read_bytes()
    functions = json.loads(functions_bytes)
    code = next(group['instructions'] for group in json.loads(flow_bytes) if group['name'] == 'Station')
    for row in code:
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 4
        start = entry['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw

    def body(name):
        owner = next(row for row in functions if row['region'] == 'Station' and row['name'] == name)
        rows = [row for row in code if owner['offset'] <= row['offset'] < owner['end_offset']]
        assert rows and rows[0]['address'] == owner['address']
        return owner, rows

    def operations(name):
        return [row['operation'] for row in body(name)[1]]

    table = next(row for row in json.loads(map_bytes) if row['path'] == 'Source/Station/Data/InterfaceItems.asm')
    assert (table['slot'], table['origin'], table['length']) == (4, 0xF0FD, 737)
    start = entry['offset'] + table['offset']
    records = disk[start:start + table['length']]
    assert sha256(records).hexdigest() == table['sha256']
    pointers = {int.from_bytes(records[16 * key + 12:16 * key + 14], 'little'): key for key in range(46)}
    assert len(pointers) == 46 and all(pointer >> 8 != 1 for pointer in pointers)
    protected = {address for pointer in pointers for address in (pointer + 1, pointer + 2)}
    protected.update(0xF0FD + 16 * key + offset for key in range(46) for offset in (6, 7, 12, 13))
    list_area = set(range(0xF3DE, 0xF4BA))
    assert not protected & list_area

    # Проверка всего тела перестановки, включая поиск маркера и фиксированный LDIR.
    expected_move = '''PUSH DE | PUSH BC | PUSH HL | LD HL,(#9CA6) | LD C,(HL) | INC HL | LD B,(HL)
DEC B | JR Z,#BE7F | INC B | INC HL | INC BC | LD A,(BC) | CP E | JP NZ,#BE3E
INC BC | LD A,(BC) | CP D | JP NZ,#BE3E | DEC BC | DEC BC | PUSH HL | PUSH DE | PUSH BC
LD D,H | LD E,L | DEC DE | DEC DE | LD BC,#0080 | LDIR | POP BC | POP DE | POP HL
DEC HL | DEC HL | XOR A | INC HL | LD E,(HL) | INC HL | INC A | DEC E | JP NZ,#BE66
DEC A | LD (HL),#01 | INC HL | LD (HL),#01 | DEC HL | DEC HL | LD (HL),B | DEC HL
LD (HL),C | LD H,B | LD L,C | POP BC | POP BC | POP DE | RET | POP BC | LD (HL),B
DEC HL | LD (HL),C | INC HL | INC HL | LD (HL),#01 | INC HL | LD (HL),#01 | LD H,B
LD L,C | POP BC | POP DE | XOR A | INC A | RET'''
    assert operations('MoveItemToTail') == [text.strip() for text in re.split(r'[|\n]', expected_move) if text.strip()]
    assert operations('GetItemField') == ['PUSH BC', 'ADD HL,HL', 'ADD HL,HL', 'ADD HL,HL', 'ADD HL,HL',
        'LD C,#FD', 'ADD A,C', 'LD C,A', 'LD A,#F0', 'ADC A,#00', 'LD B,A', 'ADD HL,BC', 'OR A', 'POP BC', 'RET']
    assert operations('RestoreItemBounds') == ['XOR A', 'LD (#9A82),A', 'INC HL', 'LD E,(HL)',
        'INC HL', 'LD D,(HL)', 'DEC HL', 'DEC HL', 'CALL #BE38', 'PUSH HL', 'PUSH BC', 'PUSH IX',
        'LD H,D', 'LD L,E', 'XOR A', 'CALL #9EED', 'PUSH HL', 'POP IX',
        'LD A,(IX+#08)', 'LD (IX+#00),A', 'LD A,(IX+#09)', 'LD (IX+#01),A',
        'LD A,(IX+#0A)', 'LD (IX+#02),A', 'LD A,(IX+#0B)', 'LD (IX+#03),A',
        'POP IX', 'POP BC', 'POP HL', 'RET']
    restore_address = body('RestoreItemBounds')[0]['address']
    assert body('MoveItemToTail')[0]['address'] == 0xBE38
    assert body('GetItemField')[0]['address'] == 0x9EED
    assert operations('ResetShipPanelSelection') == ['LD (#6906),A', 'LD A,#01', 'LD (#68EB),A',
        'LD A,#FF', 'LD (#67D7),A', 'XOR A', 'LD (#79DD),A', 'LD HL,(#7A83)', 'LD A,#04',
        'CALL #9EED', 'SET 0,(HL)', 'LD HL,(#7A56)', 'LD A,#04', 'CALL #9EED', 'RES 0,(HL)',
        'LD A,#14', 'CALL #6396', 'XOR A', 'LD (#E146),A', 'LD A,#10', 'CALL #6396', 'RET']
    assert pointers[0x7A82] == 29 and pointers[0x7A55] == 28
    assert operations('SelectRamBank') == ['PUSH BC', 'LD C,A', 'LD A,(#6306)', 'AND #F8', 'OR C', 'POP BC']
    assert body('SelectRamBank')[0]['address'] == 0x6396
    assert operations('SelectMemoryPage') == ['PUSH BC', 'LD (#6306),A', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']
    ram, ram_rows = body('SelectRamBank')
    page, _ = body('SelectMemoryPage')
    assert ram_rows[-1]['address'] + len(bytes.fromhex(ram_rows[-1]['hex'])) == page['address']
    scalar_destinations = {0x78D7, 0x6ACC, 0x6906, 0x68EB, 0x67D7, 0x79DD, 0x6306, 0x9A82}
    flag_destinations = {0xF0FD + 16 * key + 4 for key in (28, 29)}
    assert not (scalar_destinations | flag_destinations) & (protected | list_area)
    callback_rows = []
    specs = [(2, 'OpenGalaxyNewsPanel', []), (3, 'OpenMapPanelGroup', ['LD A,#01', 'LD (#78D7),A']),
        (4, 'OpenContractPanels', []), (5, 'OpenTradePanels', []),
        (6, 'OpenEquipmentPanels', ['XOR A', 'LD (#6ACC),A']),
        (7, 'OpenShipPanels', ['XOR A', f"CALL #{body('ResetShipPanelSelection')[0]['address']:04X}"]),
        (9, 'OpenHelpPanels', [])]
    for key, name, prefix in specs:
        owner, rows = body(name)
        ops = [row['operation'] for row in rows]
        assert ops[:len(prefix)] == prefix
        rest = ops[len(prefix):]
        assert rest and len(rest) % 2 == 0
        group = []
        for index in range(0, len(rest), 2):
            match = re.fullmatch(r'LD HL,#([0-9A-F]{4})', rest[index])
            assert match
            pointer = int(match[1], 16)
            assert pointer in pointers
            group.append(pointers[pointer])
            assert rest[index + 1] == (f'JP #{restore_address:04X}' if index == len(rest) - 2 else f'CALL #{restore_address:04X}')
        assert len(group) == len(set(group))
        for group_key in group:
            assert not set(range(0xF0FD + 16 * group_key, 0xF101 + 16 * group_key)) & protected
        callback_rows.append(dict(activation_key=key, name=name, address=owner['address'],
            source=owner['path'], prefix=prefix, restored_keys=group,
            preserves_every_existing_key_under_lemma=True,
            post_key_set='entry_keys union restored_keys', final_key_count_bound=46))
    helper_names = ('MoveItemToTail', 'GetItemField', 'RestoreItemBounds',
                    'ResetShipPanelSelection', 'SelectRamBank', 'SelectMemoryPage')
    executed_bytes = {address for name in [item['name'] for item in callback_rows] + list(helper_names)
                      for row in body(name)[1]
                      for address in range(row['address'], row['address'] + len(bytes.fromhex(row['hex'])))}
    geometry_destinations = {0xF0FD + 16 * key + offset for item in callback_rows
                             for key in item['restored_keys'] for offset in range(4)}
    assert all(row['address'] < 0xC000 for name in ('ResetShipPanelSelection', 'SelectRamBank', 'SelectMemoryPage')
               for row in body(name)[1])
    assert not executed_bytes & (scalar_destinations | flag_destinations | geometry_destinations | list_area)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), source_map_sha256=sha256(map_bytes).hexdigest(),
        callbacks=callback_rows, callback_count=7, original_Station_instructions_checked=len(code),
        protected_index_and_handler_bytes=len(protected),
        helper_instruction_rows={name: body(name)[1] for name in ('MoveItemToTail', 'GetItemField', 'RestoreItemBounds',
            'ResetShipPanelSelection', 'SelectRamBank', 'SelectMemoryPage')},
        fixed_bank_scalar_destinations=sorted(scalar_destinations), flag_destinations=sorted(flag_destinations),
        D3D_RowOperand_write=dict(address=0xE146, physical_bank=4),
        own_destinations_do_not_overwrite_current_callback_or_helper_instructions=True,
        conditional_list_lemma=dict(unique_original_keys_at_entry=True, all_original_bindings_intact=True,
            every_restore_candidate_has_its_matching_key=True, existing_keys_are_not_removed=True,
            marker_bytes_transferred_with_at_most_45_following_pointers=True,
            maximum_following_logical_bytes=92, fixed_shift_bytes=128,
            maximum_read_address=0xF4B9, maximum_write_address=0xF4B7),
        assumptions=['Исходные обёртки связаны с индексами 0..45, таблица и слова индексов целостны',
            'База списка F3DE, уникальный список исходных рисователей и корректный ограничитель',
            'Стек не перекрывает изменяемые поля и хвост сдвига, инструкции текущих тел сохраняются',
            'На входе аппаратная страница и CurrentPage равны 10 либо 18, paging разблокирован',
            'IRQ либо не доставляются, либо сохраняют рамки, данные и страницы',
            'Между операциями нет посторонней записи в список и защищённые слова'],
        global_UI_list_invariant_or_all_callbacks_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'PanelCallbackKeyPreservationInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Семь callback: исходные тела проверены, условное сохранение всех прежних ключей установлено.')
    return result


if __name__ == '__main__':
    inspect()
