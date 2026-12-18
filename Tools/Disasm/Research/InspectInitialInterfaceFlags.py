"""Исходные Flags и замкнутость относительно пяти собственных писателей бита 0.

Документация: ../../../Docs/ItemToggle.md#исходные-flags-и-локальное-сохранение-бита-3
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from VerifySources import structure_symbols
from InterfaceStateFacts import initial_flags_comment


ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    symbols = structure_symbols()
    assert symbols['FINTERFACEITEM'] == 16 and symbols['FINTERFACEITEM.FLAGS'] == 4
    table_path = ROOT / 'Source/Station/Data/InterfaceItems.asm'
    source = table_path.read_text(encoding='utf-8')
    # Поиск настоящих имён экземпляров, числовое смещение не задаёт систему счисления метки.
    instance_names = re.findall(r'^([A-Za-z_][A-Za-z_0-9]*):\s+FInterfaceItem\s+\{', source, re.MULTILINE)
    symbol_bytes = (reports / 'Symbols.json').read_bytes()
    named_addresses = json.loads(symbol_bytes)
    assert len(instance_names) == len(set(instance_names)) == 46
    initializers = [match.groups() for line in source.splitlines()
                    if (match := re.fullmatch(r'\s*#([0-9A-F]{2}),\s*; (FInterfaceItem\.Flags, флаг, .+)', line))]
    assert len(initializers) == 46
    values = [int(value, 16) for value, _ in initializers]
    flag_rows = []
    for index, value in enumerate(values):
        comment = initializers[index][1]
        assert comment == initial_flags_comment(value)
        file_offset = 0x90FD + 16 * index + 4
        assert disk[entries[4]['offset'] + file_offset] == value
        instance = 'InterfaceItems.' + instance_names[index]
        assert named_addresses[instance] == 0x6000 + file_offset - symbols['FINTERFACEITEM.FLAGS']
        flag_rows.append(dict(index=index, instance=instance,
                              CPU_address=0x6000 + file_offset, file_offset=file_offset, value=value,
                              source_comment=comment))
    assert disk[entries[4]['offset'] + 0x93DD] == 0x80
    assert all(value & 8 == 0 for value in values)

    # Проверка машинных байтов пяти писателей, общее сохранение бита не выводится из их названий.
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    station = next(row for row in json.loads(flow_bytes) if row['name'] == 'Station')
    code = {row['address']: row for row in station['instructions']}
    expected = {0x7E38: 'CBC6', 0x7E42: 'CB86', 0x9EB1: 'EE01', 0x9EB3: '77',
                0xA80C: 'CB86', 0xA81F: 'CBC6'}
    checked = []
    for address, encoding in expected.items():
        row = code[address]
        raw = bytes.fromhex(row['hex'])
        assert raw == bytes.fromhex(encoding)
        start = entries[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
        checked.append({key: row[key] for key in ('address', 'slot', 'offset', 'operation', 'hex')})

    # Расчёт верхней оценки всех значений при произвольной последовательности собственных преобразований.
    def transforms(value):
        return value | 1, value & 0xFE, value ^ 1

    assert all((candidate & 8) == (value & 8)
               for value in range(256) for candidate in transforms(value))
    closure = set(values)
    while True:
        expanded = closure | {candidate for value in closure for candidate in transforms(value)}
        if expanded == closure:
            break
        closure = expanded
    assert len(closure) == 16 and all(value & 8 == 0 for value in closure)
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        table_source_sha256=sha256(table_path.read_bytes()).hexdigest(),
        symbol_registry_sha256=sha256(symbol_bytes).hexdigest(),
        actual_instance_names_and_symbol_addresses_checked=46,
        control_flow_sha256=sha256(flow_bytes).hexdigest(), initial_flag_rows=flag_rows,
        initial_value_counts_hex={f'{value:02X}': count for value, count in sorted(Counter(values).items())},
        all_46_initial_bit3_values_zero=True,
        original_writer_and_XOR_instructions=checked, local_store_sites=5,
        store_transforms=['value OR 1', 'value AND FE', 'value XOR 1'],
        transform_bit3_preservation_cases=256 * 3, local_value_closure=sorted(closure),
        closure_is_overapproximation_ignoring_writer_gates_and_item_selection=True,
        full_called_procedures_and_alias_writes_excluded=False,
        block_stack_IRQ_and_generated_writes_excluded=False,
        original_bit3_global_invariance_proved=False, bit3_game_purpose_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/InitialInterfaceFlagsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, initial_items=46, local_store_sites=5,
                         local_value_closure=result['local_value_closure'])))
