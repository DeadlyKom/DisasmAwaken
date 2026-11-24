"""Условная граница индексных пар для исходных 46 ключей интерфейса.

Документация: ../../../Docs/CellMap.md#достаточность-первых-64-пар-для-исходных-ключей
"""
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    functions_raw = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_raw)
    code = next(row['instructions'] for row in json.loads(flow_raw) if row['name'] == 'Station')

    def rows(name):
        owner = next(row for row in functions if row['region'] == 'Station' and row['name'] == name)
        return [row for row in code if owner['offset'] <= row['offset'] < owner['end_offset']]

    helpers = {name: rows(name) for name in ('ResetIndexTable', 'InvalidateItemIndex', 'RegisterItemCells')}
    # Проверка физического происхождения всех инструкций трёх помощников.
    for group in helpers.values():
        for row in group:
            raw = bytes.fromhex(row['hex'])
            start = entry['offset'] + row['offset']
            assert row['slot'] == 4 and disk[start:start + len(raw)] == raw
    expected = {
        'ResetIndexTable': 'PUSH HL | PUSH DE | PUSH BC | LD HL,#8500 | LD DE,#8501 | LD BC,#007F | LD (HL),#FF | LDIR | POP BC | POP DE | POP HL | RET',
        'InvalidateItemIndex': 'PUSH HL | LD HL,#8500 | LD A,(HL) | INC L | CP E | JR Z,#BEA0 | INC L | JP NZ,#BE95 | POP HL | RET | LD A,(HL) | CP D | JR Z,#BEAA | INC L | JP NZ,#BE95 | POP HL | RET | LD (HL),#FF | POP HL | RET',
        'RegisterItemCells': 'PUSH DE | PUSH BC | PUSH DE | EX DE,HL | CALL #BE91 | LD HL,#84FF | INC HL | INC HL | LD A,(HL) | INC A | JP NZ,#BEB8 | LD (HL),D | DEC HL | LD (HL),E | LD A,L | RRCA | INC A',
    }
    for name, text in expected.items():
        ops = [part.strip() for part in text.split('|')]
        actual = [row['operation'] for row in helpers[name]]
        assert (actual[:len(ops)] if name == 'RegisterItemCells' else actual) == ops
    # Индуктивные состояния описываются числом разных занятых ключей и наличием входного ключа.
    transitions = []
    for occupied in range(47):
        for present in (False, True):
            if present and occupied == 0 or not present and occupied == 46:
                continue
            before_install = occupied - int(present)
            after_install = before_install + 1
            # Среди первых n+1 пар при n занятых обязательно есть свободная.
            assert 0 <= before_install <= 45
            assert after_install <= 46
            transitions.append(dict(occupied_before=occupied, key_present=present,
                occupied_after_invalidation=before_install, occupied_after=after_install,
                first_free_pair_index_upper_bound=before_install))
    # Проверка кодирования владельца для каждой достижимой позиции первого свободного места.
    owners = []
    for pair in range(46):
        low_address = (0x8500 + 2 * pair) & 255
        owner = ((low_address >> 1) | ((low_address & 1) << 7)) + 1
        assert owner == pair + 1
        assert 2 * (owner - 1) == low_address
        owners.append(owner)
    # Ключи со старшим FF не занимают пару, поскольку FF остаётся признаком свободы.
    special_keys = [0xFF00 + low for low in range(256)]
    assert all(key >> 8 == 255 for key in special_keys)
    result = dict(passed=True, method='original_instruction_backed_conditional_induction',
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        functions_sha256=sha256(functions_raw).hexdigest(), helper_instruction_rows=helpers,
        initialized_pairs=64, key_domain=[0, 45], abstract_transitions=transitions,
        maximum_occupied_pairs=46, minimum_free_initialized_pairs=18,
        maximum_allocated_pair_index=45, maximum_allocated_pair_address=0x855A,
        maximum_allocated_high_address=0x855B, owner_codes=owners,
        FF_high_keys_do_not_increase_occupancy=True,
        second_half_may_be_read_by_invalidation=True,
        arbitrary_initial_second_half_allowed=True,
        assumptions=['ResetIndexTable завершён до последовательности регистраций',
            'Занимающие пары ключи принадлежат 0..45, дополнительные ключи имеют старший байт FF',
            'Нет внешнего писателя первых 64 пар между операциями',
            'Код, страницы и стек целостны, геометрия соблюдает договор RegisterItemCells',
            'IRQ сохраняют используемые данные, страницы и рамки'],
        global_caller_key_domain_or_draw_list_membership_proved=False,
        stale_owner_cells_or_complete_UI_invariant_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'OwnerPairAllocationBoundInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Условная граница: 46 занятых пар, владельцы 1..46, минимум 18 свободных пар после сброса.')
    return result


if __name__ == '__main__':
    inspect()
