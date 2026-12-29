"""От счётчика исходного каталога до выбора пары указателей D3D при успешном наведении.

Документация: ../../../Docs/PreviewSetup.md#выбор-из-исходного-каталога
"""
from array import array
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from CheckRowHighlight import make_context
from CheckTextStream import reference
from PreviewPriceOracle import after_cr
from InspectZ80 import ROOT
from skoolkit import CSimulator
from skoolkit.simutils import A, F, B, C, D, E, H, L, SP, get_registers


REPORTS = ROOT / 'Tools/Disasm/Reports'
RETURN = 0x3FFF


def registers(machine, **values):
    seed = get_registers(dict(SP=0x7FFE, **values), None, False)
    machine.registers[:] = array(machine.registers.typecode, seed)
    machine.memory[0x7FFE:0x8000] = b'\xff\x3f'


def price_cases(template, fast):
    # Входы рынка и отдельной собственной модели имеют разные ограничители текста.
    cursor_columns = [template[a] for a in (0xBD73, 0xBD7E, 0xBD89, 0xBD94, 0xBD9F)]
    widths = template[0x8900:0x8A00]
    cases = {}
    for selector, table, total in ((0, 0xCE40, 6), (1, 0xCE99, 4)):
        for owned in (0, 1):
            for base in range(total + int(owned and selector == 0)):
                working = bytearray(template)
                working[0xCE8C] = 13 if owned and base == 6 else 10
                if owned:
                    working[after_cr(working, table, base+2)-1] = 10
                start = after_cr(working, table, base+1)
                text = working[start:]
                for width in range(4, 33):
                    for height in range(3, 25):
                        result = reference(text, widths, 0, 24, width*8-4, height*8-11, 0, cursor_columns, (3, 4), 32)
                        count = 1 + ((result[2]-24) & 255)//8
                        assert 1 <= count <= (1 if owned else total-base)
                        # Полный вызов исходного рисователя, включая реальную печать и возврат ограничителя.
                        m, r = fast.memory, fast.registers
                        m[:] = template
                        registers(fast, AF=selector << 8, HL=owned << 8, IX=0x2468, IY=0x5C3A)
                        r[16] = base
                        m[0xAEAB], m[0xAEB3] = height*8-11, width*8-4
                        fast.run(0xE0C5, RETURN)
                        assert r[SP] == 0x8000 and r[16] == count and m[0xE148] == base
                        assert m[0x6321] == result[2] and m[0xCE8C] == working[0xCE8C]
                        assert m[0xCE40:0xCE8C] == template[0xCE40:0xCE8C]
                        assert m[0xCE8D:0xCEED] == template[0xCE8D:0xCEED]
                        cases[selector, owned, base, width, height] = count
    assert len(cases) == 21*29*22
    return cases


def build_template():
    _, _, banks = make_context()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {e['slot']: e for e in manifest['entries']}
    offset = slots[6]['offset']
    memory = bytearray(65536)
    memory[0x4000:0x8000] = bytes(banks[5])
    memory[0x8000:0xC000] = bytes(banks[2])
    memory[0xC000:0x10000] = disk[offset:offset + slots[6]['allocated_length']].ljust(0x4000, b'\x00')
    # Параметры вызывающей панели, начало окна и относительная позиция второй колонки.
    memory[0xBD73], memory[0xBD26] = 36, 0
    memory[0xAEBB], memory[0xAEBF], memory[0xAEC7], memory[0xAECB] = 3, 0, 4, 0
    return memory, bytes(banks[0]), disk, slots


def row_cases(template, page0, cases):
    # Установка только геометрии панели в станционном банке, индексы моделей не подставляются.
    fast = CSimulator(list(template))
    m, r = fast.memory, fast.registers
    m[0xC000:] = page0
    item = 0xF0FD + 25*16
    assert m[item+1] == 0 and m[item+11] == 10 and m[item+12:item+14] == b'\xe0\x67'
    extents, rows = {}, {}
    for count, height in sorted({(count, key[-1]) for key, count in cases.items()}):
        m[item+3] = height
        registers(fast, IX=item, DE=(count << 8)+27)
        fast.run(0xA28F, RETURN)
        extent = min(count*8, (height*8-32) & 0xF8)
        assert r[SP] == 0x8000 and r[D] == extent and r[E] == 27
        extents[count, height] = extent
        # Обе успешные проверки с одним и тем же Y дают одинаковое частное.
        if extent in rows:
            continue
        accepted = set()
        for y in range(192):
            m[0x6308] = y
            registers(fast, IX=item, DE=(extent << 8)+27)
            fast.run(0xA2A4, RETURN)
            assert r[SP] == 0x8000 and r[B] == 27 and r[D] == extent and r[E] == 27
            if 27 <= y < 27+extent:
                assert r[F] & 1 == 0 and r[A] == r[C] == (y-27)//8
                accepted.add(r[A])
            else:
                assert r[F] & 1
        assert accepted == set(range(extent//8))
        rows[extent] = sorted(accepted)
    return extents, rows


def model_pointers(template, page0, selections, roots):
    # Выходы исходных участков передаются далее без подстановки номера строки, базы или адресов моделей.
    fast = CSimulator(list(template))
    m, r = fast.memory, fast.registers
    offsets, targets = set(), set()
    for (selector, owned, base, row), (width, height, count) in sorted(selections.items()):
        m[:] = template
        registers(fast, AF=selector << 8, HL=owned << 8, IX=0x2468, IY=0x5C3A)
        r[16] = base
        m[0xAEAB], m[0xAEB3] = height*8-11, width*8-4
        fast.run(0xE0C5, RETURN)
        assert r[16] == count and m[0xE148] == base
        # SelectRamBank сохраняет AF'. Рисование рамки и экранные переходы в композицию не входят.
        fast.run(0x6832, 0x6836)
        assert m[0x67D2] == count
        page4 = m[0xC000:]
        m[0xC000:] = page0
        panel = 0xF0FD+25*16
        m[panel+3] = height
        m[0x6308] = 27+8*row
        registers(fast, IX=panel)
        fast.run(0x67D0, 0x67D8)
        assert r[D] == count and r[E] == 27
        fast.run(0xA28F, RETURN)
        for _ in range(2):
            r[SP] = 0x7FFE
            fast.run(0xA2A4, RETURN)
            assert r[A] == row and not r[F] & 1
        # Успешное выделение передаёт эту строку в UpdateShipListHover.
        fast.run(0x67DC, 0x67DF)
        m[0xC000:] = page4
        fast.run(0x67B2, 0x67BC)
        assert m[0x67D7] == m[0xE146] == row
        r[SP], r[B] = 0x7FFE, selector
        fast.run(0xE145, RETURN)
        number = base+row+7*selector
        assert r[SP] == 0x8000 and m[0xCDC6] == number*4
        for alternate in (False, True):
            # Условие выбора второй модели относится к предшествующему этапу построителя.
            r[SP] = 0xCDC6
            fast.run(0xECED, 0xECF2)
            assert m[0xCEFB] == 4*number
            r[A] = m[0xCEFB]
            fast.run(0xED33 if alternate else 0xED38, 0xED42)
            offset = 4*number+2*alternate
            assert m[0xCEFB] == offset and r[SP] == roots[offset]+2
            assert (r[H] << 8 | r[L]) == roots[offset]
            offsets.add(offset)
            targets.add(roots[offset])
        # Проверка сброса после ненулевых строк, с прежней базой.
        fast.run(0x7E49, 0x7E4D)
        assert m[0xE146] == 0 and m[0xE148] == base
    assert len(selections) == 42 and offsets == set(range(0, 44, 2)) and len(targets) == 10
    return dict(accepted_combinations=len(selections), pointer_reads=2*len(selections),
                table_offsets=sorted(offsets), physical_model_addresses=sorted(targets))


def inspect():
    template, page0, disk, slots = build_template()
    flow = (REPORTS / 'ControlFlow.json').read_bytes()
    checked = 0
    # Проверка физического происхождения фрагментов до подстановки входных параметров.
    ranges = {'D3D': [(0xE0C5, 0xE124), (0xE145, 0xE154), (0xECED, 0xECF2), (0xED33, 0xED42)],
              'Station': [(0x67B2, 0x67BC), (0x67D0, 0x6837), (0x7E49, 0x7E4D), (0xA280, 0xA2B4)]}
    for region in json.loads(flow):
        for row in region['instructions']:
            pc = row['address']
            if not any(start <= pc < end for start, end in ranges.get(region['name'], ())):
                continue
            data = bytes.fromhex(row['hex'])
            pos = slots[row['slot']]['offset']+row['offset']
            assert data == disk[pos:pos+len(data)] == template[pc:pc+len(data)], hex(pc)
            checked += len(data)
    assert checked == sum(end-start for pairs in ranges.values() for start, end in pairs)
    reports = {}
    def read(name):
        raw = (REPORTS / (name+'.json')).read_bytes()
        reports[name] = sha256(raw).hexdigest()
        proof = json.loads(raw)
        assert proof['passed'] and proof['original_disk_sha256'] == sha256(disk).hexdigest()
        return proof

    mode = read('PreviewMaskIndexFlowInspection')
    assert mode['inputs_sha256']['ControlFlow'] == sha256(flow).hexdigest()
    assert mode['incoming_modes'] == list(range(5))
    listing = read('PreviewOriginalModelFillModeDomainInspection')
    roots = {row['index']: row['model'] for row in listing['model_pointer_roots']}
    assert sorted(roots) == list(range(0, 44, 2))
    for offset, expected in roots.items():
        assert expected == int.from_bytes(template[0xD000+offset:0xD002+offset], 'little')
    origins = read('SkimmerSelectionOriginsInspection')
    assert origins['registered_component_writers_match_absolute_overlaps']
    assert origins['control_flow_sha256'] == sha256(flow).hexdigest()
    assert len(origins['bank4_component_writers']) == 7
    assert origins['modified_code_sha256'] == mode['inputs_sha256']['ModifiedCode']
    # Реальные рыночные базы обоих видов, корабль с индексом 6 доступна отдельно при владении.
    table = template[0x94BC:0x94DC]
    assert table == disk[slots[4]['offset']+0x34BC:slots[4]['offset']+0x34DC]
    assert sorted(set(table[::2])) == list(range(6)) and sorted(set(table[1::2])) == list(range(4))
    cases = price_cases(template, CSimulator(list(template)))
    extents, rows = row_cases(template, page0, cases)
    counts, valid, late = defaultdict(set), defaultdict(set), defaultdict(set)
    selections = {}
    for (selector, owned, base, width, height), count in cases.items():
        extent = extents[count, height]
        group = (selector, owned, base)
        counts[group].add(count)
        for row in rows[extent]:
            if width >= 8 and height >= 10:
                selections.setdefault((selector, owned, base, row), (width, height, count))
            valid[group].add(base+row+7*selector)
            assert 0 <= row < count
            if owned:
                assert row == 0
        # При первом попадании пустая область невозможна. Повторный отказ может оставить высоту в D.
        if extent:
            late[group].add(extent)
    records = []
    for key in sorted(counts):
        selector, owned, base = key
        end = base+1 if owned else (4 if selector else 6)
        assert valid[key] == {index+7*selector for index in range(base, end)}
        assert counts[key] == set(range(1, end-base+1))
        records.append(dict(selector=selector, owned=owned, base=base, counts=sorted(counts[key]),
                            model_numbers_after_success=sorted(valid[key]), late_failure_pixel_heights=sorted(late[key])))
    return dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(), control_flow_sha256=sha256(flow).hexdigest(),
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), dependency_sha256=reports,
                physical_fragment_bytes=checked, price_CPU_and_reference_cases=len(cases),
                clamp_CPU_cases=len(extents), pointer_Y_CPU_cases=192*len(rows),
                ship_bases=list(table[::2]), skimmer_bases=list(table[1::2]), catalogues=records,
                pointers=model_pointers(template, page0, selections, roots),
                only_successful_second_hit_or_row_reset=True, origin=[3, 4], item_Y=0,
                assumed_original_catalogue_valid_base_same_category_and_fresh_count=True,
                selector_one_native_entry_proved=False, late_failure_used_as_model_number=False,
                continuous_UI_or_full_frame_executed=False, IRQ_executed=False,
                CPU_execution=True, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS / 'PreviewCatalogSelectionInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('Проверены варианты каталога (21) и смещения таблицы D3D (22)')
