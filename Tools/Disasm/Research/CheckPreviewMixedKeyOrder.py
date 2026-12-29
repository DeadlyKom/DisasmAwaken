"""Зависимость порядка узлов очереди D3D от порядка вставки."""

from hashlib import sha256
from itertools import permutations
import json
import struct

from CheckStationFlightCycle import DISK, ROOT, payload
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, get_registers


def inspect():
    raw = payload(6)
    reports = ROOT / 'Tools/Disasm/Reports'
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    d3d = next(region for region in flow if region['name'] == 'D3D')
    original = b''.join(bytes.fromhex(row['hex']) for row in d3d['instructions']
                        if 0xEE24 <= row['address'] < 0xEEEE)
    assert original == raw[0x2E24:0x2EEE]

    # Идентификаторами служат три допустимых байтовых смещения моделей.
    keys = {0: (3, 1), 4: (2, 3), 8: (1, 2)}
    results = []
    for flags_by_model in ({0: 0, 4: 0, 8: 0}, {0: 0, 4: 0, 8: 0x80}):
        cases = []
        for insertion_order in permutations(keys):
            memory = bytearray(65536)
            memory[0xC000:0xC000 + len(raw)] = raw
            memory[0xCF02:0xCF04] = bytes((1, 0))
            cpu = Simulator(memory)
            expected = []
            observed_orders = []
            for model in insertion_order:
                flags = flags_by_model[model]
                third, second = keys[model]
                struct.pack_into('<H', memory, 0xDA16, third)
                struct.pack_into('<H', memory, 0xEB8D, second)
                memory[0xCEFA:0xCEFC] = bytes((flags, model))
                cpu.registers[:] = get_registers({'PC': 0xEE24, 'SP': 0x7FFE}, None, False)
                for _ in range(120):
                    if cpu.registers[PC] == 0xECAE:
                        break
                    assert 0xEE24 <= cpu.registers[PC] < 0xEEEE
                    cpu.run()

                # При выбранных ключах 1..3 знак разности совпадает с обычным сравнением целых.
                position = len(expected)
                for index, previous in enumerate(expected):
                    key = int(bool((flags | flags_by_model[previous]) & 0x80))
                    if keys[previous][key] < keys[model][key]:
                        position = index
                        break
                expected.insert(position, model)

                assert cpu.registers[PC] == 0xECAE
                assert cpu.registers[SP] == 0xC701 + 14 * (len(expected) - 1)
                assert memory[0xCF03] == 14 * len(expected)
                index = memory[0xCF02]
                observed = []
                for _ in expected:
                    assert index in range(0, 14 * len(expected), 14)
                    start = 0xC700 + index
                    index, node_flags, node_model = memory[start:start + 3]
                    assert node_flags == flags_by_model[node_model]
                    assert struct.unpack_from('<HH', memory, start + 10) == keys[node_model]
                    observed.append(node_model)
                assert index == 1 and observed == expected
                observed_orders.append(observed)
            cases.append(dict(inserted=list(insertion_order), after_each_insert=observed_orders))
        final_orders = sorted({tuple(case['after_each_insert'][-1]) for case in cases})
        if flags_by_model[8]:
            assert final_orders == [(0, 4, 8), (4, 8, 0), (8, 0, 4)]
        else:
            assert final_orders == [(0, 4, 8)]
        results.append(dict(flags_by_model=flags_by_model, final_orders=final_orders, cases=cases))
    return dict(passed=True, disk_sha256=sha256(DISK).hexdigest(),
                insertion_bytes_sha256=sha256(original).hexdigest(), keys_ThirdResult_SecondInput=keys,
                profiles=results, original_insertions=36, fixture_keys_and_flags=True,
                rendering_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = ROOT / 'Tools/Disasm/Reports/PreviewMixedKeyOrderVerification.json'
    report.write_text(json.dumps(inspect(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Сверены шесть порядков вставки для двух наборов флагов')
