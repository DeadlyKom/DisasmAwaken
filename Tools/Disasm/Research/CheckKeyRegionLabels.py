"""Политические названия из исходного STATION и полный контекст классификатора.

Документация: ../../../Docs/WorldSignature.md
"""
import collections
import json
from CheckWorldSignature import ROOT, classify_region, region_flags
from CheckRowHighlight import make_context
from CheckPreviewCoordinateMultiply import Memory
from PackedRefreshTrace import PackedRefreshTrace
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers


def m1(word):
    high, low = word >> 8, word & 255
    # Подсчёт достигнутых проверок первого прямоугольника.
    cost = 3
    if high >= 0x4A:
        cost += 2
        if high < 0x4E:
            cost += 3
            if low >= 0x36:
                cost += 3
                if low < 0x3A:
                    return cost
    # Подсчёт проверок второго прямоугольника после отказа первого.
    cost += 3
    if high >= 0x47:
        cost += 2
        if high < 0x4A:
            cost += 3
            if low >= 0x34:
                cost += 3
                if low < 0x38:
                    return cost
    # Подсчёт четырёх границ последнего прямоугольника и общего внешнего выхода.
    cost += 4
    if high < 0x47:
        return cost
    cost += 4
    if high >= 0x4A:
        return cost
    cost += 4
    if low < 0x38:
        return cost
    cost += 4
    return cost if low < 0x3B else cost + 2


def main():
    station, source, _ = make_context()
    resource = (ROOT/'Source/Station/Resources/PoliticalAreaLabels.bin').read_bytes()
    assert station[0x90B2:0x90B2 + len(resource)] == resource
    labels = resource.split(b'\n')
    assert labels[0] == labels[-1] == b'' and len(labels) == 6
    names = [line.decode('cp866') for line in labels[1:-1]]
    assert names == ['Федерация Галактики', 'Конфедерация Первых', 'Содружество Миров', 'Свободные Земли']
    # Проверка двух исходных цепочек, код A сохраняется вокруг смены банка и передаётся PrintAfterLF.
    for address, offset, raw in ((0x76FC, 0x19A8, '2a4498cd79e7083e10cd966321002822206321b2f008cd7aa3'),
                         (0x77E3, 0x1A8F, '2a3f98cd79e7083e10cd966321008022206321b2f008cd7aa3')):
        code = bytes.fromhex(raw)
        # Проверка файлового смещения перенесённого кода, текстовая таблица остаётся в исходной раскладке.
        assert 0x5CE <= offset < 0x2238 and address == 0x6322 + offset - 0x5CE
        assert bytes(station[offset:offset + len(code)]) == code
    memory = Memory([0] * 65536)
    memory[0xC000:0xC000 + len(source)] = source
    memory[0x7FFE:0x8000] = [255, 63]
    sim = Simulator(memory)
    initial = get_registers({'SP': 0x7FFE, 'DE': 0x247A, 'BC': 0x36C9,
        'IX': 0x2468, 'IY': 0x5C3A, '^HL': 0x369C, '^DE': 0x47AD,
        '^BC': 0x58BE, '^AF': 0x69CF}, None, False)
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    rows = [row for region in flow if region['name'] == 'Map'
            for row in region['instructions'] if 0xE779 <= row['address'] < 0xE7BA]
    refresh = PackedRefreshTrace(rows, 0)
    seeds = set()
    regions = collections.Counter()
    costs = collections.defaultdict(set)
    for word in range(65536):
        sim.registers[:] = initial
        r = sim.registers
        r[6:8] = [word >> 8, word & 255]
        seed = ((word >> 8) ^ word) & 255
        r[0:2] = [(word * 17) & 255, seed ^ 0x53]
        r[15], r[14], r[26], r[27], r[24] = seed, seed ^ 0xA5, seed & 1, seed % 3, 0xE779
        before = r.copy()
        memory.recording = True
        memory.writes = []
        refresh.initial_r = seed
        refresh.m1 = refresh.steps = 0
        refresh.prefix_counts.clear()
        # Проверка каждого исходного сравнения, конечных флагов и R без записи RAM.
        for _ in range(40):
            if r[24] == 0x3FFF:
                break
            refresh.before(memory, r[24], r[15])
            sim.run()
            refresh.after(r[15])
        else:
            raise AssertionError('Не завершена классификация политической области')
        region = classify_region(word)
        count = m1(word)
        refresh.finish(r[15])
        assert refresh.m1 == refresh.steps == count
        wanted = before.copy()
        wanted[:2] = [region, region_flags(word)]
        wanted[12], wanted[24] = 0x8000, 0x3FFF
        wanted[15] = (seed & 128) | ((seed + count) & 127)
        assert all(r[index] == wanted[index] for index in range(len(r)) if index != 25)
        assert not memory.writes and bytes(memory[0x7FFE:0x8000]) == b'\xff\x3f'
        regions[region] += 1
        costs[region].add(count)
        seeds.add(seed)
    assert seeds == set(range(256)) and dict(regions) == {0: 16, 1: 12, 2: 9, 3: 65499}
    report = dict(passed=True, cases=65536, names_by_code=dict(enumerate(names)),
        counts_by_region=dict(regions), M1_values_by_region={key: sorted(value) for key, value in costs.items()},
        source_labels_match_original_STATION=True, source_encoding='cp866',
        both_panel_call_chains_checked_in_original_bytes=True, labels_are_numeric_codes_not_flags=True,
        all_registers_except_T_checked=True, all_initial_R_values=True,
        every_instruction_R_and_original_bytes_checked=True, independent_M1_boundary_formula_checked=True,
        no_RAM_or_stack_writes=True, R_bit7_and_varied_I_IM_IFF_preserved=True,
        panel_paging_or_printing_executed=False, irq_executed=False, assembly_executed=False, native_execution=False)
    (ROOT/'Tools/Disasm/Reports/KeyRegionLabelsVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
