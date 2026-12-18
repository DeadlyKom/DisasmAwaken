"""Обновление списка широких векторов 688A до поиска близкой цели."""
from itertools import product
from hashlib import sha256
import json
from random import Random

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from ReferenceActionNearVectorSearch import evaluate as search
from ReferenceControlsPointRespawn import cp_flags


def check_proximity_output(baseline):
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    code = next(region for region in json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
                if region['name'] == 'Action')
    originals = {row['address']: row for row in code['instructions']}
    visited = set()
    gate_stops = {'destruction': 0, 'continue': 0}

    def run(rows, gauge, request, destruction=False):
        memory = baseline.copy()
        memory[0x688B] = len(rows)
        for index, row in enumerate(rows):
            for axis, value in enumerate(row):
                address = 0x9B27 + 12 * index + 4 * axis
                memory[address:address + 4] = list((value & 0xFFFFFFFF).to_bytes(4, 'little'))
        memory[0x6693], memory[0x668E] = 0xA5, 0x5A
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers({'PC':0x6950, 'SP':0xBFFE}, None, False)
        for _ in range(250):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                break
            visited.add(pc)
            cpu.run()
        else:
            raise AssertionError('Поиск и обновление индикатора не вернулись')
        assert (memory[0x6693], memory[0x668E], cpu.registers[SP]) == (gauge, request, 0xC000)
        result = cpu.registers[6], cpu.registers[7], cpu.registers[5]
        # Нулевая температура изолирует проверку той же шкалы в UpdateFrame.
        memory[0x6682] = 0
        cpu.registers[PC] = 0xA888
        for _ in range(7):
            pc = cpu.registers[PC]
            if pc in (0x6054, 0xA898):
                break
            visited.add(pc)
            cpu.run()
        else:
            raise AssertionError('Не достигнут выход двух проверок шкал')
        assert cpu.registers[PC] == (0x6054 if destruction else 0xA898)
        assert (memory[0x6693], memory[0x668E], cpu.registers[SP]) == (gauge, request, 0xC000)
        gate_stops['destruction' if destruction else 'continue'] += 1
        return result

    outputs = []
    for selected_middle_byte in range(256):
        gauge = min(46, ((-selected_middle_byte) & 255) >> 1)
        outputs.append(gauge)
        # Все старшие байты средних слов равны нулю, последняя компонента выигрывает равенство.
        words = [(selected_middle_byte + 1) & 255, (selected_middle_byte + 2) & 255, selected_middle_byte]
        for signs in product((False, True), repeat=3):
            values = tuple(~(word << 8) if negative else word << 8 for word, negative in zip(words, signs))
            assert run((values,), gauge, 1, 1 <= selected_middle_byte <= 164) == (selected_middle_byte, 0, 0)
    # Подходящая, но более дальняя первая запись останавливает поиск до близкой второй.
    boundary_outcomes = []
    for farther in (-65537, 65536):
        low_zero = tuple(0 if axis else farther for axis in range(3))
        h, l, index = run((low_zero, (0, 0, 0)), 0, 0xA5)
        assert (h, l, index) == (0, 1, 0)
        h, l, index = run(((0, 0, 0), low_zero), 0, 1)
        assert (h, l, index) == (0, 0, 0)
        boundary_outcomes.append(dict(outside_nearest_cell=farther, first_eligible_record_precedes_second=True))
    danger_edges = (-65536, -42241, -42240, -257, -256, -1, 0, 255, 256, 42239, 42240, 65535)
    danger_profiles = []
    for depth in danger_edges:
        folded = ~depth if depth < 0 else depth
        middle = folded >> 8
        gauge = (((256 - middle) & 255) // 2) if middle >= 165 else (46 if middle else 0)
        destruction = -42240 <= depth <= -257 or 256 <= depth <= 42239
        for x, y in ((-65536, 65535), (65535, -65536), (0, 0)):
            assert run(((x, y, depth),), gauge, 1, destruction) == (middle, 0, 0)
        danger_profiles.append(dict(depth=depth, gauge=gauge, destruction=destruction))
    for pc in visited:
        row = originals[pc]
        raw = bytes.fromhex(row['hex'])
        offset = entry['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == bytes(baseline[pc:pc + len(raw)]) == raw
    return dict(passed=True, original_disk_sha256=manifest['sha256'], cases=sum(gate_stops.values()),
                executed_original_instruction_positions=len(visited), gauge_by_selected_H=outputs,
                boundary_outcomes=boundary_outcomes, depth_boundary_profiles=danger_profiles,
                frame_gate_outcomes=gate_stops, frame_gate_start=0xA888, frame_gate_destruction_entry=0x6054,
                actual_search_and_consumer_executed=True, destruction_body_executed=False)


def main():
    baseline = flat_action()
    baseline[0xBFFE:0xC000] = [255, 63]
    rng = Random(0x688A)
    outcomes = {'empty': 0, 'moved': 0}
    results = {'near_zero': 0, 'other': 0}
    for count, serial in product(range(7), range(512)):
        memory = baseline.copy()
        memory[0x688B] = count
        components = [rng.randrange(-32768, 32768) for _ in range(3)] if serial else [0, 1, -1]
        for address, value in zip((0xE5B3, 0xE5D2, 0xE5ED), components):
            memory[address:address + 2] = list((value & 65535).to_bytes(2, 'little'))
        for address in range(0x9B27, 0x9B6F):
            memory[address] = rng.randrange(256)
        if count and serial % 4 == 0:
            for axis, value in enumerate(components):
                address = 0x9B27 + axis * 4
                sample = ((value // 4 or 1) + (serial & 0xF8)) & 0xFFFFFFFF
                memory[address:address + 4] = list(sample.to_bytes(4, 'little'))
        memory[0x6693], memory[0x668E], memory[0x9BC5] = serial & 255, 0xA5, serial >> 1
        expected = memory.copy()
        deltas = [value // 4 or 1 for value in components]
        if count:
            for address, delta in zip((0x68D5, 0x68FD, 0x6925), deltas):
                expected[address:address + 2] = list((delta & 65535).to_bytes(2, 'little'))
            for index in range(count):
                for axis, delta in enumerate(deltas):
                    address = 0x9B27 + index * 12 + axis * 4
                    value = int.from_bytes(bytes(memory[address:address + 4]), 'little')
                    expected[address:address + 4] = list(((value - delta) & 0xFFFFFFFF).to_bytes(4, 'little'))
            expected[0xBFFC:0xBFFE] = [0x53, 0x69]
        sim = Simulator(memory)
        sim.registers[:] = get_registers({'PC': 0x688A, 'SP': 0xBFFE}, None, False)
        for _ in range(700):
            if sim.registers[PC] in (0x69BE, 0x3FFF):
                break
            sim.run()
        context = (count, serial, components)
        if count:
            assert sim.registers[PC] == 0x69BE and sim.registers[SP] == 0xBFFC, context
            assert sim.registers[10:12] == list((0x9B27 + count * 12).to_bytes(2, 'big')), context
        else:
            assert sim.registers[PC] == 0x3FFF and sim.registers[SP] == 0xC000, context
        assert memory == expected, (context, [(i, a, b) for i, (a, b) in enumerate(zip(memory, expected)) if a != b][:8])
        outcomes['moved' if count else 'empty'] += 1
        if count:
            rows = tuple(tuple(int.from_bytes(bytes(expected[address:address + 4]), 'little')
                               for address in range(start, start + 12, 4))
                         for start in range(0x9B27, 0x9B27 + count * 12, 12))
            local = search(sim.registers, rows)
            for address, value in local['writes']:
                expected[address] = value
            r = local['registers']
            if r[7] == 0:
                panel = ((-r[6]) & 255) >> 1
                expected[0x6693], expected[0x668E] = min(panel, 46), 1
                af = [1, cp_flags(panel, 47)]
                results['near_zero'] += 1
            else:
                if expected[0x6693]:
                    expected[0x668E], expected[0x6693] = expected[0x6693], 0
                af = [expected[0x9BC5], cp_flags(expected[0x9BC5], r[5])]
                results['other'] += 1
            sim.run(0x69BE, 0x3FFF)
            assert sim.registers[:2] == af and sim.registers[2:12] == r[2:12], context
            assert sim.registers[SP] == 0xC000 and memory == expected, context
    report = dict(passed=True, total_cases=sum(outcomes.values()), outcomes=outcomes,
                  physical_record_counts=list(range(7)), panel_outcomes=results,
                  actual_search_executed=True, proximity_output=check_proximity_output(baseline),
                  assembly_executed=False)
    payload = json.dumps(report, indent=2) + '\n'
    (ROOT / 'Tools/Disasm/Reports/ActionWideMotionPrefixVerification.json').write_text(payload, encoding='utf-8')
    print(payload)


if __name__ == '__main__':
    main()
