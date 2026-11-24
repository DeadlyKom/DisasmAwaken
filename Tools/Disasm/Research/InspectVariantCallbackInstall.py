"""Порядок регистрации владельца, проверки геометрии и установки callback панели вариантов."""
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
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {row['address']: row for group in flow if group['name'] == 'Station'
            for row in group['instructions']}
    checked = set()

    def rows(low, high):
        result = [code[address] for address in sorted(code) if low <= address < high]
        position = low
        for row in result:
            raw = bytes.fromhex(row['hex'])
            assert row['address'] == position
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            position += len(raw)
            checked.add(row['address'])
        assert position == high
        return [row['operation'] for row in result]

    # Проверяется единственное последовательное продолжение перед началом рисователя.
    assert rows(0x7885, 0x788C) == ['LD DE,#788C', 'CALL #CB64', 'RET NZ']
    assert rows(0xCB64, 0xCB7F) == ['PUSH HL', 'LD HL,(#9CA6)', 'INC HL', 'LD A,(HL)',
        'DEC A', 'JR Z,#CB7C', 'INC A', 'CP D', 'INC HL', 'JR NZ,#CB68',
        'DEC HL', 'DEC HL', 'LD A,(HL)', 'CP E', 'INC HL', 'INC HL',
        'JR NZ,#CB68', 'LD A,#FF', 'INC A', 'POP HL', 'RET']
    # Caption и его регистрация выполняются раньше проверки пригодности периодического обновления.
    assert rows(0x788C, 0x78A9) == ['LD HL,#0000', 'CALL #CCAF', 'CALL #C287',
        'CALL #CCD4', 'LD HL,(#788D)', 'CALL #A6C4', 'LD HL,#9A58',
        'JR NC,#78A6', 'LD HL,#78D6', 'LD (#9A89),HL']
    assert rows(0xC287, 0xC2A0) == ['EXX', 'PUSH BC', 'EXX', 'PUSH HL', 'PUSH DE',
        'PUSH BC', 'PUSH HL', 'XOR A', 'CALL #9EED', 'LD C,(HL)', 'INC HL',
        'LD B,(HL)', 'INC HL', 'LD E,(HL)', 'INC HL', 'LD D,(HL)',
        'CALL #C233', 'EX (SP),HL', 'CALL #BEAE']
    assert rows(0xA6C4, 0xA6EA) == ['XOR A', 'CALL #9EED', 'LD E,(HL)', 'INC HL',
        'BIT 7,E', 'RET NZ', 'LD D,(HL)', 'INC HL', 'BIT 7,D', 'RET NZ',
        'LD A,(HL)', 'INC HL', 'LD H,(HL)', 'LD L,A', 'LD A,L', 'ADD A,E',
        'CP #21', 'RET NC', 'LD A,H', 'ADD A,D', 'CP #19', 'RET NC',
        'LD A,L', 'CP #04', 'CCF', 'RET NC', 'LD A,H', 'CP #04', 'CCF', 'RET']
    # Все прямые ссылки внутрь рисователя сохраняются с программной фазой.
    pattern = re.compile(r'(?:CALL|JP|JR)(?: (?:NZ|Z|NC|C|PO|PE|P|M),| )#([0-9A-F]{4})$')
    references = []
    for region in flow:
        for row in region['instructions']:
            match = pattern.fullmatch(row['operation'])
            if match and 0x788C <= int(match[1], 16) < 0x78BD:
                raw = bytes.fromhex(row['hex'])
                offset = entries[row['slot']]['offset'] + row['offset']
                assert disk[offset:offset + len(raw)] == raw
                references.append(dict(phase=region['name'], PC=row['address'],
                    operation=row['operation'], target=int(match[1], 16)))
    station_refs = [row for row in references if row['phase'] == 'Station']
    assert station_refs == [dict(phase='Station', PC=0x78A1, operation='JR NC,#78A6', target=0x78A6)]
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=len(checked), direct_body_references=references,
        direct_Station_entry_calls=[], sequential_entry_from_TryDrawVariantPanel=0x788B,
        TryDraw_requires_exact_pointer_788C_not_only_matching_index=True,
        callback_install_order=[dict(PC=0x7892, call='DrawCaptionItem'),
            dict(PC=0x7895, call='ResetBandMode'), dict(PC=0x789B, call='CheckItemRect'),
            dict(PC=0x78A6, store='PeriodicCall')],
        registration_inside_caption=dict(PC=0xC29D, call='RegisterItemCells',
            purpose='owner map and index pairs', draw_list_insertion_claimed=False),
        callback_targets=dict(Carry_set=0x78D6, Carry_clear=0x9A58),
        gate_uses_byte_wrapped_bounds=True, gate_prevents_prior_caption_drawing=False,
        assumptions=['Исходный код и целевые слова вызовов сохранны',
                     'Исполняется активная обёртка с допустимым индексом и геометрией Caption',
                     'Помощники нормально возвращаются по своим опубликованным договорам',
                     'TestDrawPointer получает корректный завершающийся список',
                     'Индексные пары и карта владельцев удовлетворяют RegisterItemCells',
                     'IRQ/NMI и внешние писатели не вмешиваются'],
        arbitrary_indirect_entries_and_other_list_writers_exhausted=False,
        RegisterItemCells_is_not_a_draw_list_membership_proof=True,
        callback_implies_global_panel_membership_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (ROOT / 'Tools/Disasm/Reports/VariantCallbackInstallInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Панель вариантов: точный указатель проверяется обёрткой, Caption предшествует затвору callback.')
