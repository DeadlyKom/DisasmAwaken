"""Сохранение выбранного ключа при настоящем callback открытия группы карты.

Документация: ../../../Docs/MapPanelOpening.md#callback-карты-перед-повторным-поиском-ключа
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckMusic import Simulator, get_registers, PC, SP
from CheckRowHighlight import make_context
from skoolkit.simutils import H, L, D, E, F


ROOT = Path(__file__).resolve().parents[3]
GROUP = (21, 18, 19, 12, 13, 14, 15, 17, 16, 11, 20)


def move(keys, key):
    return [item for item in keys if item != key] + [key]


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    station = disk[entry['offset']:entry['offset'] + entry['length']]
    assert len(station) == 0xA000
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    instructions = next(group['instructions'] for group in flow if group['name'] == 'Station')
    code = {row['address']: row for row in instructions}
    for row in instructions:
        raw = bytes.fromhex(row['hex'])
        assert station[row['offset']:row['offset'] + len(raw)] == raw
    assert code[0xCBFB]['operation'] == 'CALL #9E77'
    assert code[0xCBFE]['operation'] == 'CALL #BE38'
    assert code[0xCC01]['operation'] == 'JP Z,#CC19'
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    mutable = set()
    for row in json.loads(modified_bytes):
        if row.get('target_region') == 'Station':
            mutable.update(range(row['target'], row['target'] + row['size']))
    pointers, events = {}, {}
    baseline = bytearray(65536)
    fixture_station, _, banks = make_context()
    assert fixture_station == station
    baseline[0x4000:0x8000] = bytes(banks[5])
    baseline[0x8000:0xC000] = bytes(banks[2])
    baseline[0xC000:] = bytes(banks[0])
    for key in range(46):
        record = 0xF0FD + 16 * key
        pointer = int.from_bytes(baseline[record + 12:record + 14], 'little')
        assert baseline[pointer:pointer + 3] == b'\x21\x00\x00'
        baseline[pointer + 1:pointer + 3] = key.to_bytes(2, 'little')
        mutable.update((pointer + 1, pointer + 2))
        pointers[key] = pointer
        events[key] = int.from_bytes(baseline[record + 6:record + 8], 'little') + 3
    assert len(set(pointers.values())) == 46
    cases = {}
    # Подготовленные уникальные списки с ключом 20 и без него, активная кнопка 3 присутствует всегда.
    for present in (False, True):
        seed = [3] + ([20] if present else []) + [key for key in range(46) if key not in (3, 20)]
        for length in range(2 if present else 1, len(seed) + 1):
            keys = seed[:length]
            for order in (keys, list(reversed(keys)), keys[len(keys) // 2:] + keys[:len(keys) // 2]):
                cases[20, tuple(order)] = 'selected_20_present' if present else 'selected_20_absent'
    for selected in range(46):
        keys = list(range(46))
        for order in (keys, list(reversed(keys)), keys[23:] + keys[:23]):
            cases[selected, tuple(order)] = 'full_list_selected_key'
    profiles, visited = [], set()
    for (selected, initial_keys), kind in cases.items():
        memory = bytearray(baseline)
        memory[0xF3DE:0xF5DE] = bytes(512)
        blob = b''.join(pointers[key].to_bytes(2, 'little') for key in initial_keys) + b'\x01\x01'
        memory[0xF3DE:0xF3DE + len(blob)] = blob
        memory[0x9CA6:0x9CA8] = b'\xDE\xF3'
        memory[0x9E78] = 255
        memory[0x9E7E:0x9E80] = (3).to_bytes(2, 'little')
        memory[0x9E8B:0x9E8D] = (0x7AC4).to_bytes(2, 'little')
        # Бит запрета контура исключает геометрию и HALT, сам callback не подменяется.
        memory[0xF0FD + 3 * 16 + 4] |= 16
        memory[0x7FFE:0x8000] = b'\xFF\x3F'
        bitmap = bytes(memory[0x4000:0x5B00])
        cpu = Simulator(memory)
        registers = get_registers(dict(PC=0xCBF2, SP=0x7FFE, AF=0, DE=selected,
            HL=events[selected], IX=0xF0FD + 16 * selected, IY=0x5C3A), None, False)
        cpu.registers[:] = registers
        in_second_move = False
        second_move_append = False
        for steps in range(100000):
            pc = cpu.registers[PC]
            if pc == 0xCC01:
                break
            assert pc in code, hex(pc)
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            assert all(address in mutable or memory[address] == value
                       for address, value in enumerate(raw, pc)), hex(pc)
            assert not row['operation'].startswith(('OUT', 'HALT'))
            if pc == 0xCBFE:
                in_second_move = True
            if in_second_move and pc == 0xBE7F:
                second_move_append = True
            visited.add(pc)
            cpu.run()
        else:
            raise AssertionError('Не достигнут возврат второго MoveItemToTail')
        expected = move(list(initial_keys), 3)
        for key in GROUP:
            expected = move(expected, key)
        expected = move(expected, selected)
        assert len(expected) <= 46 and len(set(expected)) == len(expected)
        actual = []
        inverse = {pointer: key for key, pointer in pointers.items()}
        for index in range(47):
            pointer = int.from_bytes(memory[0xF3DE + 2 * index:0xF3E0 + 2 * index], 'little')
            if pointer >> 8 == 1:
                break
            assert pointer in inverse
            actual.append(inverse[pointer])
        else:
            raise AssertionError('Нет ограничителя списка')
        assert actual == expected and selected in actual and 20 in actual
        assert in_second_move and not second_move_append
        assert cpu.registers[H] * 256 + cpu.registers[L] == pointers[selected]
        assert cpu.registers[D] * 256 + cpu.registers[E] == selected
        assert cpu.registers[SP] == 0x7FF8
        assert memory[0x7FF8:0x7FFE] == bytes((0x44, 0, selected, 0)) + (0xF0FD + 16 * selected).to_bytes(2, 'little')
        assert memory[0x9E78] == 0 and memory[0x9E8B:0x9E8D] == b'\x58\x9A'
        assert bytes(memory[0x4000:0x5B00]) == bitmap
        # После callback ключ 20 уже последний, эта ветвь завершает RepaintItemCore без вызова рисователя.
        normal_return = selected == 20
        if normal_return:
            assert cpu.registers[F] & 64
            for _ in range(100):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:
                    break
                assert pc in code
                raw = bytes.fromhex(code[pc]['hex'])
                assert all(address in mutable or memory[address] == value
                           for address, value in enumerate(raw, pc))
                visited.add(pc)
                cpu.run()
            else:
                raise AssertionError('Не завершён путь AlreadyLast')
            assert cpu.registers[SP] == 0x8000
        profiles.append(dict(kind=kind, selected_key=selected, initial_keys=list(initial_keys),
            final_keys=actual, instructions_to_second_move_return=steps,
            original_DrawHandler_returned=True, second_move_Append_taken=False,
            selected_key_20_full_return=normal_return))
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(), profiles=profiles, cases=len(profiles),
        relocation_fixture_sha256=sha256((Path(__file__).parent / 'CheckRowHighlight.py').read_bytes()).hexdigest(),
        runtime_Station_code_relocation_prepared_by_existing_fixture=True,
        active_key=3, callback=0x7AC4, group_keys=list(GROUP), visited_PCs=sorted(visited),
        original_CloseActiveItem_OpenMapPanelGroup_and_MoveItemToTail_executed=True,
        every_executed_instruction_PC_qualified_and_original_bytes_checked_except_registered_mutable_bytes=True,
        callback_not_substituted=True, source_wrapper_indices_bound_by_fixture=True,
        six_byte_RepaintFrame_preserved=True,
        active_item_bit4_set_to_skip_geometry=True, initial_lists_and_active_state_prepared=True,
        normal_UI_reachability_or_all_callbacks_proved=False,
        original_46_key_unique_list_and_valid_stack_required=True,
        indirect_code_mutation_and_all_IRQ_states_exhausted=False,
        assembly_executed=False, native_execution=False)
    (reports / 'MapCallbackSelectedKeyVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Callback карты: {len(profiles)} составных сценариев, выбранный ключ сохранён.')
    return result


if __name__ == '__main__':
    check()
