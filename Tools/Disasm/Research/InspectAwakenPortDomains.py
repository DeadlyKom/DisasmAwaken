"""Адреса портов в зарегистрированных инструкциях Awaken.

Документация: ../../../Docs/ArchiveMenuHandoff.md#порты-вне-вызовов-пзу
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectMusicOutputPortDomain import BRANCH, qualify
from InspectZ80 import ROOT, decoder
from CheckMusic import Simulator, SP


BASE = ROOT / 'Tools/Disasm'
REPORTS = BASE / 'Reports'
PORT = re.compile(r'^(IN|OUT|INI|IND|OUTI|OUTD|INIR|INDR|OTIR|OTDR)\b')
FDC = {0x1F, 0x3F, 0x5F, 0x7F, 0xFF}
# Границы исходных участков с присваиванием C или BC, оба адреса входят.
WINDOWS = {
    'Intro': ((0x65BC, 0x65BF), (0x65E4, 0x65E7), (0x6A0D, 0x6A10), (0x6A50, 0x6A53)),
    'StationBoot': ((0x421D, 0x422A),),
    'Station': ((0x63A3, 0x63A6), (0x65C1, 0x65C4), (0x65DF, 0x660A), (0x6643, 0x6680),
                (0x7E66, 0x7E69), (0x9B2E, 0x9B5D), (0x9B68, 0x9B73), (0xA11E, 0xA140)),
    'ActionBoot': ((0x6003, 0x601A),),
    'Action': ((0x6F26, 0x6F53), (0x71AA, 0x71AF), (0x420D, 0x4210), (0x7622, 0x7625),
               (0xAB1C, 0xAB1F), (0xECAF, 0xECF3), (0xECFC, 0xED44), (0xED46, 0xED8C)),
    'Controls': ((0xDAE6, 0xDAFA), (0xDB2A, 0xDB49), (0x5E31, 0x5E37),
                 (0x5E3C, 0x5E47), (0x400D, 0x4014), (0x4202, 0x4205)),
    'Final': ((0x600E, 0x6011), (0x6025, 0x6053), (0x609A, 0x609F), (0x60AC, 0x60B1),
              (0x614A, 0x614F), (0x6158, 0x615B), (0x616F, 0x6174)),
    'StationExit': ((0x420F, 0x4212),),
    'StationFinalExit': ((0x400E, 0x4011), (0x4024, 0x402B)),
}


def read(name):
    return json.loads((REPORTS / (name + '.json')).read_bytes())


def disk_code():
    disk = (BASE / 'Disk/original.trd').read_bytes()
    manifest = json.loads((BASE / 'Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] and len(disk) == 655360
    entries = {e['slot']: e for e in manifest['entries']}
    result = {}
    for group in read('ControlFlow'):
        memory = bytearray(65536)
        rows = group['instructions']
        code = result[group['name']] = {r['address']: r for r in rows}
        assert len(code) == len(rows)
        # Адреса CPU повторяются в разных окнах. Для каждого окна отдельно
        # восстанавливаем именно его исходные байты из занятых секторов.
        for pc, row in code.items():
            entry = entries[row['slot']]
            raw = bytes.fromhex(row['hex'])
            assert 0 <= row['offset'] <= entry['allocated_length'] - len(raw)
            offset = entry['offset'] + row['offset']
            assert raw == disk[offset:offset + len(raw)]
            memory[pc:pc + len(raw)] = raw
        # Сверка всех мнемоник, включая обращения к портам вне выбранных участков.
        parser = decoder(memory)
        for pc, row in code.items():
            instruction, = parser.disassemble(pc, pc + 1, 'h')
            assert instruction.bytes.hex() == row['hex'].lower() and instruction.operation == row['operation'], (
                group['name'], pc, instruction.operation, row['operation'])
    assert sum(map(len, result.values())) == 50959
    return result, manifest['sha256']


def span(code, start, end):
    pc = start
    data = bytearray()
    while pc <= end:
        row = code[pc]
        chunk = bytes.fromhex(row['hex'])
        data.extend(chunk)
        pc += len(chunk)
    assert pc == end + len(bytes.fromhex(code[end]['hex']))
    return bytes(data)


def contexts(groups):
    # Три числовых попадания в команды OUT банка 0. Писатель #AB1F
    # подключает банк 1, где по тем же адресам начинаются команды Controls.
    action, controls = groups['Action'], groups['Controls']
    assert span(action, 0xAB1B, 0xAB22) == bytes.fromhex('C5 01 FD 7F ED 79 C1 C9')
    assert span(action, 0x6011, 0x601A) == bytes.fromhex('3E 11 CD 1B AB 08 CD F3 EC CD 28 ED')
    assert span(action, 0x602A, 0x6030) == bytes.fromhex('3E 11 CD 1B AB 08 CD F3 EC')
    assert controls[0xECF3]['operation'] == 'CP #64'
    assert controls[0xED28]['operation'] == 'LD (#EFC1),SP'
    for pc in (0xECF3, 0xED28):
        assert action[pc]['operation'] == 'OUT (C),A' and action[pc]['slot'] == 17
        assert controls[pc]['slot'] == 23
    incoming = []
    for phase, limits in WINDOWS.items():
        for start, end in limits:
            span(groups[phase], start, end)
            for pc, row in groups[phase].items():
                jump = BRANCH.fullmatch(row['operation'])
                if jump and start < int(jump[1], 16) <= end and not start <= pc <= end:
                    incoming.append((phase, pc, int(jump[1], 16)))
    assert sorted(incoming) == [('Action', 0x6017, 0xECF3), ('Action', 0x601A, 0xED28),
                                ('Action', 0x6030, 0xECF3)]
    # В условной перенесённой обёртке переключение по #DB40 на банк 0
    # предшествует вызову ClearWorkBuffer. Дочерний цикл не трогает BC'.
    assert span(action, 0xD10A, 0xD12B) == bytes.fromhex(
        'ED 73 29 D1 31 00 8C 21 FF FF 06 60' + ' E5' * 16 + ' 10 EE 31 00 00 C9')
    assert span(controls, 0xDB3E, 0xDB49) == bytes.fromhex('3E 10 ED 79 D9 CD 0A D1 D9 3E 11 ED 79')
    # Вход обработчика клавиши сохраняет BC в рамке. Возвращаемся
    # на #6F4E лишь при выполнении договора обработчика.
    assert span(action, 0x6F3B, 0x6F53) == bytes.fromhex(
        'E5 D5 C5 DD E5 1A 6F 13 1A 67 3A 5F A8 A7 11 4E 6F D5 E9 DD E1 C1 D1 E1 18 D3')
    return incoming


def collect(groups):
    seen = set()
    sites = defaultdict(set)
    # Состояние на пути включает пару C и C', а также известные
    # младшие байты слов стека. Ветвления по флагам допускают оба исхода.
    for phase, limits in WINDOWS.items():
        code = groups[phase]
        for start, end in limits:
            stack = (0xFD,) if (phase, start) == ('Controls', 0x5E31) else ()
            pending = [(start, None, None, stack)]
            while pending:
                pc, c, alt, stack = pending.pop()
                if not start <= pc <= end:
                    continue
                key = (phase, pc, c, alt, stack)
                if key in seen:
                    continue
                seen.add(key)
                assert len(stack) < 8 and len(seen) < 1000
                row = code[pc]
                following = pc + len(bytes.fromhex(row['hex']))
                op = row['operation']
                if PORT.match(op):
                    assert op in ('IN A,(C)', 'OUT (C),A', 'OUTI') and c is not None
                    sites[phase, pc].add(c)
                elif m := re.fullmatch(r'LD (?:BC|C),#([0-9A-F]+)', op):
                    c = int(m[1], 16) & 255
                elif op == 'EXX':
                    c, alt = alt, c
                elif op == 'LDIR':
                    c = 0
                elif op.startswith('PUSH '):
                    stack += (c if op == 'PUSH BC' else None,)
                elif op.startswith('POP '):
                    if op == 'POP BC':
                        c = stack[-1]
                    stack = stack[:-1]
                elif op == 'JP (HL)':
                    assert (phase, pc) == ('Action', 0x6F4D)
                    following, c, alt, stack = 0x6F4E, None, None, stack[:-1]
                elif op == 'CALL #D10A':
                    assert phase == 'Controls' and pc == 0xDB43
                    c = None
                elif jump := BRANCH.fullmatch(op):
                    assert op.startswith(('JR ', 'JP '))
                    pending.append((int(jump[1], 16), c, alt, stack))
                    if ',' not in op:
                        continue
                else:
                    # Только проверенные группы, не меняющие C, C' и кадры PUSH.
                    assert op.startswith(('LD A,', 'LD B,', 'LD E,', 'LD DE,', 'LD HL,', 'LD L,', 'LD H,', 'LD SP,',
                                          'LD (', 'CP ', 'AND ', 'OR ', 'ADD A,', 'SET ', 'SUB ')) or op in (
                        'DEC L', 'DEC E', 'INC A', 'INC IX', 'INC DE', 'INC HL', 'RLCA', 'RRCA', 'RLC E',
                        'RRC B', 'XOR A', 'SRL A'), (phase, pc, op)
                pending.append((following, c, alt, stack))

    # В Music адреса портов проверяет существующий анализ двух участков AY.
    for item in qualify(groups['Music'])['sites']:
        sites['Music', item['pc']].update(p & 255 for p in item['ports'])
    totals = Counter()
    rows = []
    for phase, code in groups.items():
        for pc, row in code.items():
            op = row['operation']
            if not PORT.match(op):
                continue
            direction = 'IN' if op.startswith('IN') else 'OUT'
            if '(#' in op:
                assert (phase, pc) not in sites
                assert bytes.fromhex(row['hex'])[0] == (0xDB if direction == 'IN' else 0xD3)
                sites[phase, pc].add(bytes.fromhex(row['hex'])[1])
            choices = sites[phase, pc]
            assert len(choices) == 1, (phase, pc, choices)
            low, = choices
            if direction == 'OUT':
                assert low in (0xFD, 0xFE)
            else:
                assert low in (0xDF, 0xFE, 0xFD, 0x1F)
            totals[f'{direction}_{low:02X}'] += 1
            rows.append(dict(phase=phase, pc=pc, slot=row['slot'], offset=row['offset'], low=low, op=op))
    assert len(rows) == len(sites) == 135
    return totals, rows, len(seen)


def stack_port(groups):
    # Проверка зависимости адреса OUT исключительно от слова перед POP BC.
    # Рабочая копия и SP взяты из проверки старого загрузчика, порты
    # регистрируются без реального подключения какого-либо устройства.
    class Monitor:
        def write_port(self, registers, port, value, offset=0):
            self.samples.append((port, value))

    segment = span(groups['Controls'], 0x5E31, 0x5E37)
    assert segment == bytes.fromhex('C1 31 00 00 3E 11 ED 79')
    memory = [0] * 65536
    memory[0x5E31:0x5E39] = segment
    memory[0x5E33:0x5E35] = [0xF8, 0xBF]
    cpu = Simulator(memory)
    ports = Monitor()
    cpu.set_tracer(ports)
    reached = Counter()
    for word in range(65536):
        memory[0xBFF0:0xBFF2] = [word & 255, word >> 8]
        cpu.registers[SP] = 0xBFF0
        ports.samples = []
        cpu.run(start=0x5E31, stop=0x5E39)
        assert ports.samples == [(word, 0x11)] and cpu.registers[SP] == 0xBFF8
        if word & 255 in FDC:
            reached[word & 255] += 1
    assert reached == {low: 256 for low in FDC}
    return dict(words=65536, stop=0x5E39, expected_stack_word=0x7FFD, data=0x11,
                conditional_FDC_low_counts=dict(reached), hardware_port_decoding=False)


def verify():
    code, original = disk_code()
    alternate = contexts(code)
    totals, rows, states = collect(code)
    assert totals == dict(OUT_FD=101, OUT_FE=6, IN_FE=15, IN_FD=6, IN_DF=5, IN_1F=2)
    assert [(r['phase'], r['pc']) for r in rows if r['low'] in FDC] == [
        ('StationBoot', 0x4209), ('Station', 0x663C)]
    assert span(code['StationBoot'], 0x41F8, 0x420B) == bytes.fromhex(
        '3E 02 32 CD 66 21 00 00 22 50 65 21 00 60 22 B3 64 DB 1F E6 1F')
    assert span(code['Station'], 0x6638, 0x663C) == bytes.fromhex('3E 00 A7 C0 DB 1F')
    # Проверка границы на изменённых только в памяти инструкциях.
    probes = (('Intro', 0x65BC, 'LD BC,#7F1F'), ('ActionBoot', 0x6017, 'NOP'),
              ('Final', 0x6042, 'POP DE'), ('Action', 0xED46, 'LD C,#3F'))
    for phase, pc, op in probes:
        altered = dict(code)
        altered[phase] = dict(code[phase])
        altered[phase][pc] = dict(code[phase][pc], operation=op)
        try:
            collect(altered)
        except AssertionError:
            continue
        raise AssertionError((phase, pc, op))
    stack = stack_port(code)
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=original, dependencies={name: sha256((ROOT / path).read_bytes()).hexdigest()
                    for name, path in (('music', 'Tools/Disasm/Research/InspectMusicOutputPortDomain.py'),
                                       ('control_flow', 'Tools/Disasm/Reports/ControlFlow.json'))},
                  phases=len(code), instructions=sum(map(len, code.values())), sites=rows, counts=totals,
                  local_states=states, calls_to_Controls_in_bank_1=alternate, synthetic_changes_rejected=len(probes),
                  legacy_conditional_OUT=stack, no_FDC_OUT_on_qualified_paths=True,
                  assumptions=['Вход с начала локального участка и исходные присваивания C',
                    'Исправная рамка CPU, обычные возвраты обработчиков и доступное переключение банков',
                    'Копия временной обёртки в фиксированной памяти для кода после первого OUT',
                    'Слово #7FFD на стеке при выполнении POP BC перед #5E37'],
                  ROM_instructions_included=False, all_generated_paths_proved=False,
                  game_reachability_of_nonstandard_ports_proved=False, full_disk_IO_graph=False,
                  assembly_executed=False, native_execution=False)
    path = REPORTS / 'AwakenPortDomainsInspection.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(dict(sites=len(rows), counts=totals, states=states, probes=len(probes), stack_words=stack['words']))


if __name__ == '__main__':
    verify()
