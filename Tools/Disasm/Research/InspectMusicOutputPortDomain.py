"""Область адресов всех зарегистрированных OUT музыки, независимо от данных AY.

Документация: ../../../Docs/MusicAyOutput.md#статическая-область-адресов-портов
Документация: ../../../Docs/StationInterrupt.md#команды-out-музыки-и-неизменность-страницы
"""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import ROOT


POSITIONS = {name: index for index, name in enumerate('BCDE')}
RANGES = ((0xDB7C, 0xDB8C), (0xE30D, 0xE37C))
BRANCH = re.compile(r'(?:JP|JR|CALL|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]+)')


def qualify(code):
    pending = [(start, (None,) * 4) for start, end in RANGES]
    seen, exits = set(), set()
    ports = defaultdict(set)
    while pending:
        pc, previous = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 5000
        if pc == 0xE37C:
            exits.add(pc)
            continue
        assert any(start <= pc < end for start, end in RANGES)
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        values = list(previous)
        if operation.startswith('OUT '):
            assert operation.startswith('OUT (C),') and values[0] is not None and values[1] is not None
            ports[pc].add(values[0] * 256 + values[1])
        elif operation == 'OUTI':
            assert values[0] is not None and values[1] is not None
            # Z80 уменьшает B до выдачи адреса порта OUTI, C не изменяется.
            values[0] = (values[0] - 1) & 255
            ports[pc].add(values[0] * 256 + values[1])
        elif match := re.fullmatch(r'LD (BC|DE),#([0-9A-F]{4})', operation):
            offset, value = POSITIONS[match[1][0]], int(match[2], 16)
            values[offset], values[offset + 1] = value >> 8, value & 255
        elif match := re.fullmatch(r'LD ([BCDE]),([BCDE])', operation):
            values[POSITIONS[match[1]]] = values[POSITIONS[match[2]]]
        elif match := re.fullmatch(r'LD ([BCDE]),#([0-9A-F]{2})', operation):
            values[POSITIONS[match[1]]] = int(match[2], 16)
        elif operation == 'DEC D':
            # Значение данных регистра AY не требуется для адреса, цикл допускает обе стороны NZ.
            values[2] = None
        elif operation == 'RET':
            exits.add(pc)
            continue
        elif match := re.fullmatch(r'(?:JP|JR) \w+,#([0-9A-F]+)', operation):
            pending.extend(((int(match[1], 16), tuple(values)), (following, tuple(values))))
            continue
        else:
            # Перечисленные команды не меняют B, C, D и E, неизвестная команда отклоняется.
            assert operation.startswith(('LD SP,', 'LD HL,', 'LD A,', 'LD (#', 'LD (HL),',
                                         'ADD A,', 'INC L', 'OR A')), operation
        pending.append((following, tuple(values)))
    expected = {pc for pc, row in code.items()
                if row['operation'].split(' ', 1)[0] in {'OUT', 'OUTI', 'OUTD', 'OTIR', 'OTDR'}}
    assert set(ports) == expected and len(ports) == 30
    union = set().union(*ports.values())
    assert all(port & 0x8002 != 0 for port in union)
    assert union == {0xFFFD, 0xBFFD, 0xBEFD}
    assert len(seen) == 81 and exits == {0xDB8B, 0xE37C}
    return dict(states=len(seen), port_instruction_count=len(ports), ports=sorted(union),
                exits=sorted(exits), sites=[dict(pc=pc, operation=code[pc]['operation'], ports=sorted(values))
                                          for pc, values in sorted(ports.items())])


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_data = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    group = next(group for group in json.loads(flow_data) if group['name'] == 'Music')
    code = {row['address']: row for row in group['instructions']}
    incoming = []
    # Проверка исходных байтов и всех прямых входов музыки в два участка настройки портов.
    for row in group['instructions']:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        if match := BRANCH.fullmatch(row['operation']):
            target = int(match[1], 16)
            for start, end in RANGES:
                if start <= target < end and not start <= row['address'] < end:
                    assert target == start
                    incoming.append(dict(pc=row['address'], target=target, operation=row['operation']))
    assert len(code) == 1381
    assert {(row['pc'], row['target']) for row in incoming} == {(0xDB08, 0xDB7C), (0xE2FC, 0xE30D)}
    result = qualify(code)
    # Отрицательные контроли адреса #7FFD и неотслеживаемого источника старшего байта порта.
    setup = next(pc for pc, row in code.items() if 0xE30D <= pc < 0xE319
                 and row['operation'] == 'LD BC,#FFFD')
    reload_b = next(pc for pc, row in code.items() if pc > 0xE319 and row['operation'] == 'LD B,E')
    for pc, operation in ((setup, 'LD BC,#7FFD'), (reload_b, 'LD B,A')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=operation)
        try:
            qualify(changed)
        except AssertionError:
            pass
        else:
            raise AssertionError('Не отклонён повреждённый контрольный вариант')
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        control_flow_sha256=sha256(flow_data).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_music_instructions_checked=len(code), result=result,
        roots=[start for start, end in RANGES], incoming_direct_control_transfers=incoming,
        paging_decode_mask=0x8002, paging_decode_value=0,
        no_port_matches_7FFD_decode=True, negative_controls_rejected=2,
        CPU_executed=False, assembly_executed=False,
        prerequisites=['Исходные команды и константы портов сохранены',
                       'Участки вывода входят через их начала или исходные внутренние ветви'],
        excluded=['Произвольные косвенные входы или возвраты в середину участков',
                  'Внешняя самомодификация команд и констант портов',
                  'Память проигрывателя и другие эффекты ISR', 'Полный аппаратный IRQ и слышимое аудио'])
    (ROOT / 'Tools/Disasm/Reports/MusicOutputPortDomainInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, states=result['states'], port_instructions=result['port_instruction_count'],
                ports=result['ports'], no_7FFD_decode=True, negative_controls_rejected=2)


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False))
