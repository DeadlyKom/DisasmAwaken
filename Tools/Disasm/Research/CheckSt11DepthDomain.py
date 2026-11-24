"""Домен глубины полного St11 при фиксированной матрице, без подмены проектора.

Документация: ../../../Docs/ActionPerspective.md#домен-знака-глубины-полного-st11
"""
from collections import Counter
from hashlib import sha256
import json

from CheckActionParameterActivation import ROOT, RecordedBanks, flat_action
from CheckMusic import Simulator, get_registers
from PreviewVertexProductsOracle import general
from ReferenceActionVertexGroup import group
from ReferenceActionPerspective import project
from ActionModelPhysicalData import model_path, parse


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    entry = entries[24]
    source = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    assert sha256(source).hexdigest() == entry['sectors_sha256']
    packets = json.loads((reports / 'ActionModelPacketsVerification.json').read_bytes())
    packet = next(row for row in packets['packets'] if row['offset'] == 0x2152)
    raw, _ = parse((ROOT / model_path(0x2152)).read_text('utf-8'))
    assert raw == source[packet['offset']:packet['end']]
    coefficients = ((90, 166, 0), (90, 90, 0), (0, 0, 127))
    vertices = []
    # Восстановление всех локальных вершин исходных групп в физическом порядке.
    for record in packet['fixed_groups']:
        offset = record['offset']
        assert source[offset:offset + 4] == bytes([record['mask'], *record['components']])
        words, depths = general(coefficients, record['components'])
        result = group(words, depths, record['mask'], (472, 0, 0), 5, 4, ((0, 0), 0, 0, 0))
        vertices.extend((depth, packed & 255, packed >> 8) for packed, depth in result['vertices'])
    assert len(vertices) == 18 and packet['scale_exponent'] == 5
    terms = [((v[0] if v[0] < 128 else v[0] - 256) * 16) for v in vertices]
    intervals = []
    active = None
    # Проверка всего слова базы, только исходный Sign после оборачивания, без проверок осей.
    for base in range(65536):
        allowed = all(((base + term) & 65535) < 32768 for term in terms)
        if allowed and active is None:
            active = base
        if not allowed and active is not None:
            intervals.append([active, base - 1])
            active = None
    if active is not None:
        intervals.append([active, 65535])
    # Сопоставление перебора с пересечением обычных целочисленных неравенств.
    low, high = -min(terms), 32767 - max(terms)
    assert 0 <= low <= high < 32768 and intervals == [[low, high]]
    bases = sorted({0, 38, 472, 32767, 32768, 65535, low - 1, low, low + 1, high - 1, high, high + 1})
    code = [row for region in json.loads((reports / 'ControlFlow.json').read_bytes())
            if region['name'] == 'Action' for row in region['instructions']
            if 0xD7A0 <= row['address'] < 0xDBBD]
    flat = flat_action()
    # Сверка исполняемого проектора с исходными секторами до подготовки операндов.
    for row in code:
        data = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(data)] == data
        assert bytes(flat[row['address']:row['address'] + len(data)]) == data
    baseline = [bytearray([0xA0 + i] * 0x4000) for i in range(8)]
    for bank, start in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        baseline[bank][:] = bytes(flat[start:start + 0x4000])
    profiles = []
    # Исполнение всех вершин на обеих границах и контрольных базах с полным сравнением RAM.
    for base in bases:
        reasons = Counter()
        for index, vertex in enumerate(vertices):
            memory = RecordedBanks(banks=[bytearray(bank) for bank in baseline], out7ffd=16)
            for address, value in ((0xD7A2, base), (0xD7C4, 0), (0xD9B6, 0)):
                memory[address], memory[address + 1] = value & 255, value >> 8
            for address in (0xD7AC, 0xD7C7, 0xD9B9):
                memory[address] = 1
            stack = 0x8E04 + 5 * index
            initial = get_registers({'PC': 0xD7A0, 'SP': stack, 'HL': 0x3FFF,
                'AF': vertex[0] << 8, 'DE': vertex[2] << 8 | vertex[1], 'BC': 0x369C,
                '^AF': 0xDEF0, '^BC': 0x9ABC, '^DE': 0x5678, '^HL': 0x1234,
                'IX': 0xABCD, 'IY': 0x5C3A}, None, False)
            expected = project(vertex, (base, 0, 0), 5, stack, tuple(initial[16:18]), 0x9ABC)
            assert (expected['reason'] == 'negative_depth') == (((base + terms[index]) & 65535) >= 32768)
            wanted = list(initial)
            wanted[0:2], wanted[16:18] = expected['af'], expected['alt_af']
            for position, key in ((18, 'alt_bc'), (20, 'alt_de'), (22, 'alt_hl')):
                value = expected[key]
                wanted[position:position + 2] = [value >> 8, value & 255]
            wanted[12], wanted[24] = stack + 5, 0x3FFF
            banks = [bytearray(bank) for bank in memory.banks]
            writes = []
            updates = [(stack - 2, expected['first']), (stack - 4, expected['second'])]
            if expected['save_depth']:
                updates.append((0xD9C3, expected['depth']))
            for address, value in updates:
                bank = 2 if address < 0xC000 else 0
                for shift, byte in enumerate(value.to_bytes(2, 'little')):
                    offset = (address + shift) & 0x3FFF
                    banks[bank][offset] = byte
                    writes.append((bank, offset, byte))
            cpu = Simulator(memory)
            cpu.registers[:] = initial
            memory.writes, memory.recording = [], True
            for _ in range(512):
                if cpu.registers[24] == 0x3FFF:
                    break
                cpu.run()
            else:
                raise AssertionError('Нет косвенного продолжения проектора')
            memory.recording = False
            compared = (*range(13), 14, *range(16, 25), 26, 27)
            assert all(cpu.registers[i] == wanted[i] for i in compared), (base, index)
            assert memory.banks == banks and Counter(memory.writes) == Counter(writes)
            reasons[expected['reason']] += 1
        profiles.append(dict(base=base, reasons=dict(reasons)))
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        model='St11', model_offset=0x2152, model_source=model_path(0x2152),
        coefficients=coefficients, exponent=5, local_vertices=vertices, scaled_depth_terms=terms,
        all_65536_base_words_checked=True, sign_admitted_intervals=intervals,
        analytic_intersection=[low, high], CPU_profiles=profiles, CPU_vertex_calls=18 * len(bases),
        projector_instructions_verified=len(code), full_banks_and_write_multiplicity_compared=True,
        contract_registers_except_R_and_T_compared=True,
        full_axis_admission_or_no_marker_proved=False, original_group_CPU_execution=False,
        all_orientations_checked=False, natural_game_placement_proved=False,
        queue_byte_unusedness_proved=False, assembly_executed=False, native_execution=False)
    (reports / 'St11DepthDomainVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('passed', 'sign_admitted_intervals', 'CPU_vertex_calls')}))


if __name__ == '__main__':
    main()
