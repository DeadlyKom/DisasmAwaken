"""Границы вычисляемых переходов Station при поиске входа CopyWindowIcon."""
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
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    source = disk[entry['offset']:entry['offset'] + entry['length']]
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    station = next(row for row in json.loads(flow_bytes) if row['name'] == 'Station')
    code = {row['address']: row for row in station['instructions']}
    checked = set()

    def rows(low, high):
        result = [code[address] for address in sorted(code) if low <= address < high]
        assert result and result[0]['address'] == low
        position = low
        for row in result:
            raw = bytes.fromhex(row['hex'])
            assert row['address'] == position
            assert source[row['offset']:row['offset'] + len(raw)] == raw
            position += len(raw)
            checked.add(row['address'])
        assert position == high
        return [row['operation'] for row in result]

    jumps = [row['address'] for row in code.values()
             if row['operation'] in ('JP (HL)', 'JP (IX)', 'JP (IY)')]
    fill_sites = list(range(0xA0A5, 0xA0B4, 2))
    pending = [0x7F2F, 0x9D20, 0x9E09]
    assert sorted(jumps) == sorted([0x66D2, *fill_sites, *pending])
    assert all(code[address]['operation'] == 'JP (HL)' for address in jumps)
    icon_body = set(range(0xA020, 0xA05B))

    # Проверяется полный префикс выбора направления, изменяющие E команды перечислены явно.
    pointer = rows(0x6688, 0x66D3)
    expected = ['LD E,A', 'LD HL,#66E8', 'XOR A', 'LD D,A']
    for index in range(6):
        if index:
            expected.append('XOR A')
        expected += ['RRC E', 'ADC A,A', 'OR (HL)', 'LD (HL),A']
        if index != 5:
            expected.append('INC HL')
    expected += ['RRC E', 'RES 5,E', 'RES 6,E', 'LD HL,#66EE', 'ADD HL,DE',
                 'LD A,(HL)', 'INC HL', 'LD H,(HL)', 'LD L,A', 'LD DE,#66D3',
                 'PUSH DE', 'LD BC,(#6307)', 'LD E,#01', 'LD D,#00', 'LD A,#00', 'JP (HL)']
    assert pointer == expected
    direction_raw = source[0x66EE - 0x5D54:0x670E - 0x5D54]
    assert len(direction_raw) == 32
    handlers = [int.from_bytes(direction_raw[index:index + 2], 'little') for index in range(0, 32, 2)]
    assert all(target in code and target not in icon_body for target in handlers)
    pointer_cases = []
    for value in range(64):
        rotated = value
        for _ in range(7):
            rotated = (rotated >> 1) | ((rotated & 1) << 7)
        offset = rotated & ~0x60
        assert offset == 2 * (value & 15) and 0 <= offset <= 30
        pointer_cases.append(dict(input=value, offset=offset, target=handlers[offset // 2]))

    # Проверяется исходная формула длины и сохранение HL до каждого повторного входа.
    assert rows(0xA070, 0xA084) == ['LD A,(#AEB3)', 'RRA', 'RRA', 'RRA', 'AND #1F',
        'SUB #1F', 'NEG', 'ADD A,A', 'LD C,A', 'LD B,#00', 'LD HL,#A0C4', 'ADD HL,BC']
    suffix = rows(0xA084, 0xA0C4)
    assert all(not operation.startswith(('LD H,', 'LD L,', 'LD HL,', 'POP HL', 'EX ', 'ADD HL,', 'INC HL', 'DEC HL'))
               for operation in suffix)
    kernel = rows(0xA0C4, 0xA102)
    assert kernel == ['LD (DE),A', 'INC E'] * 29 + ['LD (DE),A', 'LD E,C', 'INC D', 'RET']
    fill_targets = sorted({0xA0C4 + 2 * (31 - (width >> 3)) for width in range(8, 256)})
    assert fill_targets == list(range(0xA0C4, 0xA102, 2))
    assert not icon_body.intersection(fill_targets)
    assert all(code[target]['operation'] in ('LD (DE),A', 'INC D') for target in fill_targets)
    assert {0xA0C4 + 2 * (31 - (width >> 3)) for width in range(8)} == {0xA102}
    # Сверяются имена и физические слова всех исходных записей, без допущения неизменности во время игры.
    structures = structure_symbols()
    assert structures['FINTERFACEITEM'] == 16
    assert structures['FINTERFACEITEM.EVENTHANDLER'] == 6
    assert structures['FINTERFACEITEM.DRAWHANDLER'] == 12
    table_path = ROOT / 'Source/Station/Data/InterfaceItems.asm'
    table_text = table_path.read_text('utf-8')
    symbol_bytes = (reports / 'Symbols.json').read_bytes()
    symbols = json.loads(symbol_bytes)
    fields = {}
    for field, offset in (('EventHandler', 6), ('DrawHandler', 12)):
        names = re.findall(r'@?([\w.]+),\s*; FInterfaceItem\.' + field + r'\s*$', table_text, re.M)
        assert len(names) == 46 and len(set(names)) == 46
        items = []
        for index, name in enumerate(names):
            position = 0x90FD + 16 * index + offset
            word = int.from_bytes(source[position:position + 2], 'little')
            assert symbols[name] == word and word in code
            target = (word + 3) & 65535 if field == 'EventHandler' else word
            assert target in code and target not in icon_body
            for address in (word, target):
                row = code[address]
                raw = bytes.fromhex(row['hex'])
                assert source[row['offset']:row['offset'] + len(raw)] == raw
                checked.add(address)
            items.append(dict(index=index, CPU_address=position + 0x6000,
                              source_name=name, stored_word=word, dispatch_target=target))
        fields[field] = items
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        checked_original_instructions=len(checked), computed_jump_sites=sorted(jumps),
        pointer_jump=dict(PC=0x66D2, input_cases=pointer_cases,
                          original_direction_words=handlers, input_high_two_bits_clear_required=True),
        fill_jumps=dict(PCs=fill_sites, valid_pixel_width_cases=248, targets=fill_targets,
                        HL_preserved_by_each_original_kernel=True,
                        width_0_to_7_target=0xA102, width_0_to_7_excluded=True),
        conditionally_excluded_sites=sorted([0x66D2, *fill_sites]),
        remaining_handler_dependent_sites=pending,
        original_item_handlers=dict(table_source_sha256=sha256(table_path.read_bytes()).hexdigest(),
            symbol_registry_sha256=sha256(symbol_bytes).hexdigest(), physical_words_checked=92,
            fields=fields, all_original_dispatch_targets_outside_icon_body=True,
            runtime_pointer_invariance_proved=False,
            draw_list_containing_only_original_DrawHandler_words_proved=False,
            MoveItemToTail_append_argument_is_original_DrawHandler_proved=False),
        excluded_from_CopyWindowIcon_body=[0xA020, 0xA05B], end_exclusive=True,
        assumptions=['Исходные opcode и таблица направлений не изменены',
                     'ApplyPointerInput получает A=0..63',
                     'В FillWindowBody TextWindow.Width=8..255 пикселей',
                     'Цепочка возвратов заливки и вызывающий стек исправны',
                     'Нет вмешательства IRQ/NMI или иных писателей во время выбранного пути'],
        remaining_handler_producers_exhausted=False, other_phase_entries_exhausted=False,
        CopyWindowIcon_globally_unused_proved=False, Flags_bit3_global_invariant_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/StationComputedIconEntriesInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Station: 12 вычисляемых переходов, 9 условно исключены, 3 зависят от обработчиков.')
