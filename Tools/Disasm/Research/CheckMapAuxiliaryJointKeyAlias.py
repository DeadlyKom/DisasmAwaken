"""Совместное изменение Unknown02/03 и кода одиннадцатого ключа, без подмены маркера.

Документация: ../../../Docs/AuxiliaryMapPoints.md#совместный-код-и-координаты-одиннадцатого-ключа
"""
from hashlib import sha256
from collections import Counter
import json
from pathlib import Path
import sys

from CheckMapScene import ROOT, marker
from CheckRowHighlight import make_context
from CheckMusic import Simulator, get_registers, PC, SP


def main(*, joint_xy=False):
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocations = {row['slot']: row for row in manifest['entries']}
    _, source, banks = make_context()
    allocation = allocations[7]
    assert bytes(source) == disk[allocation['offset']:allocation['offset'] + allocation['length']]
    memory = bytearray(65536)
    memory[0x4000:0x8000] = bytes(banks[5])
    memory[0x8000:0xC000] = bytes(banks[2])
    memory[0xC000:0xC000 + len(source)] = source
    memory[0x7FFE:0x8000] = bytes.fromhex('ff3f')
    cpu = Simulator(memory)
    initial = get_registers(dict(SP=0x7FFE, HL=0x1357, DE=0, BC=0x369C,
                                AF=0x5A5D, IX=0x2468, IY=0x5C3A), None, False)
    cpu.registers[:] = initial
    cpu.run(0xC49B, 0x3FFF)
    cpu.registers[:] = initial
    cpu.registers[6:8] = [95, 127]
    cpu.run(0xD0C3, 0x3FFF)
    memory[0x6300:0x6306] = bytes.fromhex('fdfdffff8060')
    bitmap = bytes((index * 73 + 19) & 255 for index in range(6912))
    memory[0x4000:0x5B00] = bitmap
    baseline = bytes(memory)
    assert baseline[0x99A3:0x99AF] == bytes([0, 0] + [1] * 8 + [0, 0x81])
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    reached = set()
    profiles, cases, alias_calls = [], 0, 0
    stops = Counter()
    compact_marker_calls = 0
    code10_values = (1,) if joint_xy else (0, 1, 127)
    for position in ((None,) if joint_xy else (2, 3)):
        positive_images = {code10: set() for code10 in code10_values}
        coordinates = []
        for value in range(65536 if joint_xy else 256):
            reference_positive_image = None
            for code10 in code10_values:
                memory[:] = baseline
                if joint_xy:
                    memory[0x99A5:0x99A7] = bytes([value >> 8, value & 255])
                else:
                    memory[0x99A3 + position] = value
                memory[0x99AD] = code10
                snapshot = bytes(memory[0x997B:0x99AF])
                expected, calls = bytearray(bitmap), []
                # Расчёт реальных ключей, одиннадцатый использует те же изменённые байты кодов.
                for index, code in enumerate(memory[0x99A3:0x99AF]):
                    if code >= 128:
                        stop_index = index
                        break
                    if code:
                        address = 0x997B + 4 * index
                        a, b, c, d = memory[address:address + 4]
                        calls.append((address, a, b, c, d))
                        marker(expected, source, 0xCEC3, a * 256 + c, b * 256 + d,
                               0xFFFD, 0xFFFD, 128, 96)
                else:
                    raise AssertionError('Исходная граница 81 не найдена')
                if joint_xy:
                    # Независимая свёртка чётных одинаковых XOR-маркеров в формулу двух координат.
                    x, y = value >> 8, value & 255
                    compact = bytearray(bitmap)
                    if x < 128:
                        if y >= 128:
                            origin_marker = x != 0
                        else:
                            origin_marker = bool(x) != bool(y)
                        if origin_marker:
                            marker(compact, source, 0xCEC3, 0, 0, 0xFFFD, 0xFFFD, 128, 96)
                            compact_marker_calls += 1
                        if y < 128:
                            marker(compact, source, 0xCEC3, x, y, 0xFFFD, 0xFFFD, 128, 96)
                            compact_marker_calls += 1
                    assert compact == expected
                    expected = compact
                stops[stop_index] += 1
                cpu.registers[:] = initial
                cpu.registers[PC] = 0xC0F9
                observed = []
                for _ in range(30000):
                    pc = cpu.registers[PC]
                    if pc == 0xC124:
                        break
                    reached.add(pc)
                    if pc == 0xC231:
                        r = cpu.registers
                        observed.append((r[8] * 256 + r[9], r[5], r[4], r[3], r[2]))
                    cpu.run()
                else:
                    raise AssertionError(('Цикл не завершился', position, value, code10))
                assert observed == calls
                assert memory[0x4000:0x5B00] == expected
                assert bytes(memory[0x997B:0x99AF]) == snapshot
                r = cpu.registers
                assert r[SP] == 0x7FFE
                assert r[8] * 256 + r[9] == 0x997B + 4 * stop_index
                assert r[6] * 256 + r[7] == 0x99A4 + stop_index
                alias = [row for row in observed if row[0] == 0x99A3]
                assert bool(alias) == (memory[0x99A5] < 128 and memory[0x99A6] < 128 and code10 > 0)
                if alias:
                    _, a, b, c, d = alias[0]
                    assert a == b == 0
                    expected_xy = (value >> 8, value & 255) if joint_xy else ((value, 1) if position == 2 else (1, value))
                    assert (c, d) == expected_xy
                    alias_calls += 1
                    if code10 == 1 and (not joint_xy or value in (0, 1, 127, 256, 257, 0x7F00, 0x7F7F)):
                        coordinates.append([value, c, d])
                if not joint_xy and 1 <= value < 128:
                    image = bytes(memory[0x4000:0x5B00])
                    positive_images[code10].add(sha256(image).hexdigest())
                    if code10 == 1:
                        reference_positive_image = image
                    if code10 == 127:
                        assert image == reference_positive_image
                cases += 1
        if not joint_xy:
            assert len(positive_images[0]) == 1
            assert len(positive_images[1]) > 1 and positive_images[1] == positive_images[127]
        profiles.append(dict(field='Unknown02_and_Unknown03' if joint_xy else 'Unknown' + str(position).zfill(2),
            cases=65536 if joint_xy else 256 * 3,
            positive_value_distinct_bitmaps=None if joint_xy else {str(k): len(v) for k, v in positive_images.items()},
            alias_coordinates_by_byte=coordinates))
    # Проверка всех достигнутых команд по физическим байтам, подготовка окна не считается частью наблюдаемого цикла.
    rows = {row['address']: row for group in flow if group['name'] == 'Map' for row in group['instructions']}
    assert reached.issubset(rows)
    for pc in reached:
        row = rows[pc]
        raw = bytes.fromhex(row['hex'])
        start = allocations[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    assert (cases, alias_calls) == ((65536, 16384) if joint_xy else (1536, 512))
    if joint_xy:
        assert stops == {2: 32768, 3: 16384, 11: 16384}
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), map_sha256=sha256(source).hexdigest(),
        cases=cases, fields=[2, 3], values_per_field=256, code10_values=list(code10_values),
        full_joint_Unknown02_Unknown03_domain=joint_xy,
        stop_index_counts=dict(stops), compact_XOR_marker_calls=compact_marker_calls,
        joint_XY_piecewise_bitmap_oracle_checked=joint_xy,
        alias_calls=alias_calls, original_reached_instructions_checked=len(reached), profiles=profiles,
        actual_marker_without_stubs=True, exact_marker_arguments_and_stop_pointers=True,
        bitmap_attributes_and_input_region_checked=True, own_key_positive_values_equivalent_with_code10_zero=not joint_xy,
        positive_values_not_globally_bitmap_equivalent_when_code10_positive=True,
        positive_code10_1_and_127_same_result_in_these_profiles=not joint_xy,
        original_code10_positive_reachability_proved=False, global_field_roles_proved=False,
        full_joint_code_space_exhausted=False, viewport=[128, 96], origin=[0xFFFD, 0xFFFD],
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    filename = 'MapAuxiliaryJointXYVerification.json' if joint_xy else 'MapAuxiliaryJointKeyAliasVerification.json'
    (reports / filename).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=cases, alias_calls=alias_calls,
                         distinct_positive_images=[row['positive_value_distinct_bitmaps'] for row in profiles])))


if __name__ == '__main__':
    if sys.argv[1:] == ['--joint-xy']:
        main(joint_xy=True)
    else:
        assert not sys.argv[1:]
        main()
