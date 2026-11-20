"""Сравнение полного рисователя цепочки при изменении только битов Layout 7..6.

Документация: ../../../Docs/MapPointChain.md#сравнение-старших-битов-layout
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckMapPointChain import ROOT, Simulator, get_registers, PC
from CheckRowHighlight import make_context


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    _, source, banks = make_context()
    baseline = bytearray(65536)
    baseline[0x4000:0x8000] = bytes(banks[5])
    baseline[0x8000:0xC000] = bytes(banks[2])
    baseline[0xC000:0xC000 + len(source)] = source
    # Проверка исходных команд карты до каких-либо изменений тестового контекста.
    checked = 0
    for group in json.loads(flow_bytes):
        if group['name'] != 'Map':
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            assert baseline[row['address']:row['address'] + len(raw)] == raw
            checked += 1
    initial = get_registers(dict(SP=0x7FFE, HL=0x993D, DE=0x9970,
        BC=0x36C9, AF=0x5A5D, IX=0x2468, IY=0x5C3A,
        **{'^HL': 0x369C, '^DE': 0x47AD, '^BC': 0x58BE, '^AF': 0x69CF}), None, False)
    baseline[0x7FFE:0x8000] = bytes((255, 63))
    # Создание исходными командами тех же таблиц, что использует широкая модель цепочки.
    sim = Simulator(baseline)
    sim.registers[:] = initial
    sim.registers[4:6] = [240, 248]
    sim.run(start=0xC49B, stop=0x3FFF)
    profiles = []
    fixtures = (
        ('inside', [(10 + i * 19, 15 + i * 13) for i in range(10)]),
        ('side_clip', [(-20, 30), (280, 100)] * 5),
        ('common_outside', [(-80 + i * 3, 20 + i * 11) for i in range(10)]),
        ('equal', [(90, 70)] * 10),
    )
    # Сравнение одинаковых списков, различается только старшая пара битов заголовка.
    for name, coordinates in fixtures:
        for count in range(11):
            for style in range(4):
                runs = []
                for high in range(4):
                    memory = bytearray(baseline)
                    record = bytearray()
                    for x, y in coordinates[:count]:
                        wx, wy = 0x4000 + x, 0x4000 + y
                        record.extend((wx >> 8, wy >> 8, wx & 255, wy & 255, 0xA7))
                    memory[0x993D:0x996F] = record + bytes([0xA7]) * (50 - len(record))
                    memory[0x9970:0x997B] = bytes([(high << 6) | (style << 4) | count]) + bytes(
                        i * 5 for i in range(count)) + bytes([0xA7]) * (10 - count)
                    memory[0x6300:0x6304] = bytes((0, 0, 0x40, 0x40))
                    sim = Simulator(memory)
                    sim.registers[:] = initial
                    sim.registers[PC] = 0xD1AC
                    trace = bytearray()
                    for steps in range(200000):
                        pc = sim.registers[PC]
                        if pc == 0x3FFF:
                            break
                        trace.extend(pc.to_bytes(2, 'little'))
                        sim.run()
                    else:
                        raise AssertionError(('step_limit', name, count, style, high))
                    # Сохранённый входной Layout исключается из сравнения, остальные байты сравниваются.
                    assert memory[0x9970] == (high << 6) | (style << 4) | count
                    memory[0x9970] = (style << 4) | count
                    result = (bytes(memory), tuple(sim.registers), bytes(trace))
                    if runs:
                        assert result == runs[0], (name, count, style, high,
                            [i for i, (a, b) in enumerate(zip(result[0], runs[0][0])) if a != b][:8])
                    runs.append(result)
                profiles.append(dict(fixture=name, count=count, style=style, high_variants=4,
                    instructions=steps, PC_trace_sha256=sha256(runs[0][2]).hexdigest()))
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_Map_instructions_checked=checked, profiles=profiles,
        paired_groups=len(profiles), CPU_executions=4 * len(profiles),
        count_domain=list(range(11)), style_domain=list(range(4)), high_bit_domain=list(range(4)),
        full_PC_trace_identical=True, all_final_simulator_registers_including_T_identical=True,
        full_64K_memory_identical_except_input_Layout=True,
        calls_stubbed=False, all_possible_coordinates_and_indices_tested=False,
        other_Layout_consumers_exhausted=False, high_bit_global_purpose_proved=False,
        synthetic_table_alignment_DE=0xF0F8, IRQ_executed=False,
        assembly_executed=False, native_execution=False)
    (reports / 'MapOrderHighBitsVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, paired_groups=len(profiles), CPU_executions=4 * len(profiles))))


if __name__ == '__main__':
    check()
