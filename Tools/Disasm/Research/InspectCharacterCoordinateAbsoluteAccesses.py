"""Абсолютные обращения к восьми координатам персонажей в двух SAVE-контекстах.

Документация: ../../../Docs/AuxiliaryMapPoints.md#абсолютные-обращения-к-восьми-координатным-ключам
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from StationLegacyReturnPublication import inspect_delta
from CheckMapCharacterTextIdentity import constant_HL_candidates, check_constant_prefix_controls

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
PAIR = r'(?:HL|DE|BC|SP|IX|IY)'


def absolute_access(operation):
    """Числовой адрес RAM и ширина доступа, без присвоения банкового владельца."""
    # Исключение адресов портов до распознавания операнда в скобках.
    if operation.startswith(('IN ', 'OUT ')):
        return None
    match = re.search(r'\(#([0-9A-F]{4})\)', operation)
    if not match:
        return None
    # Расчёт ширины исходных Z80-форм загрузки и сохранения регистровой пары.
    word = re.fullmatch(r'LD ' + PAIR + r',\(#[0-9A-F]{4}\)|LD \(#[0-9A-F]{4}\),' + PAIR,
                        operation)
    return int(match[1], 16), 2 if word else 1


def touched(operation, watched):
    access = absolute_access(operation)
    if access is None:
        return []
    address, width = access
    return sorted(watched.intersection((address + index) & 65535 for index in range(width)))


def inspect():
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    # Преобразование адресов по исходному переносу SAVE, без замены банков числовым совпадением.
    keys = [dict(index=index, station=0x997B + 4 * index,
                 action=0x9BBD + (0x997B + 4 * index - 0x983B), size=4)
            for index in range(2, 10)]
    watched = {row[context] + byte for row in keys
               for context in ('station', 'action') for byte in range(4)}
    assert len(watched) == 64
    assert watched == set(range(0x9983, 0x99A3)) | set(range(0x9D05, 0x9D25))
    # Проверка включения предыдущего байта слова и исключения соседних адресов и портов.
    controls = []
    for first, end in ((0x9983, 0x99A3), (0x9D05, 0x9D25)):
        fixtures = [(f'LD A,(#{first:04X})', [first]),
                    (f'LD (#{end-1:04X}),A', [end-1]),
                    (f'LD HL,(#{first-1:04X})', [first]),
                    (f'LD (#{end-1:04X}),IY', [end-1]),
                    (f'LD A,(#{first-1:04X})', []),
                    (f'LD (#{end:04X}),HL', []),
                    (f'OUT (#{first:04X}),A', []),
                    (f'LD HL,#{first:04X}', [])]
        for operation, expected in fixtures:
            actual = touched(operation, watched)
            assert actual == expected, (operation, actual, expected)
            controls.append(dict(operation=operation, expected=expected, actual=actual))
    counts, candidates, pointer_literals = {}, [], []
    flow = json.loads(flow_bytes)
    functions_bytes = (REPORTS / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    # Поиск непосредственных оснований включает также первые два ключа всей таблицы.
    pointer_domain = set(range(0x997B, 0x99A3)) | set(range(0x9CFD, 0x9D25))
    for region in flow:
        counts[region['name']] = len(region['instructions'])
        for row in region['instructions']:
            # Сверка каждой исследуемой инструкции с физическими байтами исходного образа.
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            addresses = touched(row['operation'], watched)
            if addresses:
                candidates.append(dict(region=region['name'], pc=row['address'],
                    slot=row['slot'], offset=row['offset'], operation=row['operation'],
                    addresses=addresses, bank_owner_not_inferred=True))
            match = re.fullmatch(r'LD (HL|DE|BC|IX|IY),#([0-9A-F]{4})', row['operation'])
            if match and int(match[2], 16) in pointer_domain:
                pointer_literals.append(dict(region=region['name'], pc=row['address'],
                    slot=row['slot'], offset=row['offset'], operation=row['operation'],
                    register=match[1], value=int(match[2], 16)))
    assert [(row['region'], row['pc'], row['value']) for row in pointer_literals] == [
        ('Station', 0x9D1B, 0x9D21), ('Map', 0xC0F9, 0x997B)]
    # Вывод точных констант HL внутри поддерживаемых прямолинейных префиксов.
    prefixes = constant_HL_candidates(flow, functions, watched)
    assert [(row['region'], row['value']) for row in prefixes['candidates']] == [('Station', 0x9D21)]
    prefix_controls = check_constant_prefix_controls()
    station = {row['address']: row for region in flow if region['name'] == 'Station'
               for row in region['instructions']}
    continuation = [station[pc] for pc in (0x9D1B, 0x9D1E, 0x9D1F, 0x9D20, 0x9D21, 0x9D22)]
    # Проверка собственного продолжения после RET рисователя вместо трактовки числа как адреса данных ACTION.
    assert [row['operation'] for row in continuation] == [
        'LD HL,#9D21', 'PUSH HL', 'EX DE,HL', 'JP (HL)', 'POP HL', 'JP #9D10']
    owners = [row for row in functions if row['region'] == 'Station'
              and row['slot'] == 4 and row['offset'] <= continuation[0]['offset'] < row['end_offset']]
    assert len(owners) == 1 and owners[0]['name'] == 'RebuildInterface'
    # Проверка точного изменения прежнего реестра, а не механическая замена числа инструкций.
    publication = inspect_delta()
    assert sum(counts.values()) == 50959
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        instruction_counts_by_region=counts, original_instructions_checked=sum(counts.values()),
        legacy_return_publication=publication, keys=keys, watched_addresses=sorted(watched),
        classifier_controls=controls, absolute_access_candidates=candidates,
        immediate_pair_pointer_literals=pointer_literals,
        pair_pointer_literal_domain=sorted(pointer_domain),
        constant_HL_prefixes=prefixes, constant_HL_synthetic_CPU_controls=prefix_controls,
        prefix_classifier_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckMapCharacterTextIdentity.py').read_bytes()).hexdigest(),
        stationary_continuation=dict(function=owners[0], instructions=continuation,
            return_target=0x9D21, normal_drawer_RET_and_intact_stack_required=True,
            numeric_literal_used_as_return_target_not_coordinate_pointer=True),
        coordinate_entity_binding_proved=False, all_runtime_writers_exhausted=False,
        indexed_computed_block_stack_ROM_and_generated_accesses_not_excluded=True,
        original_map_consumer_remains=True, CPU_executed=True,
        CPU_scope='20 synthetic constant-prefix controls only, game not executed',
        assembly_executed=False, native_execution=False)
    (REPORTS / 'CharacterCoordinateAbsoluteAccessesInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"{sum(counts.values())} инструкций, 64 байта координат, {len(controls)} контролей, "
          f"абсолютных кандидатов {len(candidates)}, буквальных указателей {len(pointer_literals)}, "
          f"константных HL-кандидатов {len(prefixes['candidates'])}.")
    return report


if __name__ == '__main__':
    inspect()
