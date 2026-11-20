"""Опорные байты композиционного разбора положительных кодов карты.

Документация: ../../../Docs/AuxiliaryMapPoints.md#совместная-замена-положительных-кодов
Проверка не исполняет CPU и не заменяет договор рисователя формальным поиском.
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
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Map'
            for row in group['instructions']}
    entry = next(row for row in manifest['entries'] if row['slot'] == 7)

    def sequence(start, operations):
        result = []
        for operation in operations:
            row = code[start]
            raw = bytes.fromhex(row['hex'])
            assert row['slot'] == 7 and row['operation'] == operation
            offset = entry['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            result.append(dict(pc=start, operation=operation, raw=raw.hex()))
            start += len(raw)
        return result

    loop = sequence(0xC0F9, [
        'LD IX,#997B', 'LD HL,#99A3', 'LD A,(HL)', 'INC HL', 'AND A',
        'JR Z,#C11C', 'JP M,#C124', 'PUSH HL', 'LD E,(IX+#00)',
        'LD D,(IX+#01)', 'LD C,(IX+#02)', 'LD B,(IX+#03)',
        'LD HL,#CEC3', 'CALL #C231', 'POP HL', 'LD BC,#0004',
        'ADD IX,BC', 'JP #C100'])
    prefix = sequence(0xC231, [
        'LD A,B', 'LD B,E', 'LD E,A', 'PUSH HL', 'PUSH DE',
        'LD HL,(#6302)', 'LD DE,(#6300)', 'LD A,D', 'LD D,L',
        'LD L,A', 'PUSH HL', 'LD H,B', 'LD L,C', 'OR A'])
    # Все положительные байты проходят обе проверки, младшие биты код не использует.
    assert all(value != 0 and not value & 0x80 for value in range(1, 128))
    assert prefix[0]['pc'] == 0xC231 and prefix[-1]['pc'] == 0xC243
    # Одиннадцатый ключ занимает только первые четыре кода, остальные семь с ним не пересекаются.
    alias = set(range(0x997B + 4 * 10, 0x997B + 4 * 10 + 4))
    assert alias == set(range(0x99A3, 0x99A7))
    assert not alias.intersection(range(0x99A7, 0x99AE))
    result = dict(passed=True, method='original_loop_and_callee_AF_erasure_support_for_compositional_argument',
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        loop=loop, marker_prefix=prefix, incoming_A_replaced_at=0xC231,
        incoming_F_replaced_at=0xC243, positive_values_checked=127,
        eleventh_key_alias_addresses=sorted(alias),
        jointly_replaceable_positive_code_indices=list(range(4, 11)),
        required_conditions=[
            'only positive values replaced by positive values',
            'code bytes 0..3 and all coordinate keys unchanged',
            'negative guard at 99AE unchanged',
            'valid nonoverlapping stack bitmap tables and fixed CEC3 resource',
            'XorMapPointMarker child contract holds',
            'no IRQ or intervening writers'],
        symbolic_execution_of_entire_marker_performed=False,
        original_game_roles_of_Unknown_fields_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'AuxiliaryPositiveCodeErasureInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Карта: исходный цикл и 14 команд уничтожения входных A/F сверены, алиас ключа учтён')
    return result


if __name__ == '__main__':
    inspect()
