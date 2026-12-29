"""Явные обращения к точке прицела и условный диапазон двух её писателей.

Документация: ../../../Docs/ActionAimFollow.md#условный-диапазон-точки-и-управление
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectRenderHeaderAbsoluteAccesses import absolute_operand

ROOT = Path(__file__).resolve().parents[3]


def check_marker_positions(disk, entries, flow):
    """Замыкание двух преобразований из дискового центра и фактические записи CONTROL."""
    from ReferenceControlsMarker import marker
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import PC, SP

    class Trace(bytearray):
        def __setitem__(self, key, value):
            if isinstance(key, int):
                writes.append((key, value))
            super().__setitem__(key, value)

    writes = []
    memory = Trace(65536)
    cpu = Simulator(memory)

    def run(start, stop):
        cpu.registers[PC] = start
        writes.clear()
        for _ in range(100):
            if cpu.registers[PC] == stop:
                return
            cpu.run()
        raise AssertionError((start, stop, cpu.registers[PC]))

    # Для сопровождения и возврата выбран банк 0, проверяются реальные обе половины слова.
    start = entries[17]['offset']
    memory[0x8000:] = disk[start+0x2000:start+0xA000]
    assert memory[0x9B19:0x9B1B] == bytes([119, 43])
    assert memory[0xE021] == 0
    axes = []
    for axis, center in enumerate((119, 43)):
        points = {center}
        stages = [[center, center]]
        follow, back = {}, {}
        for old in range(center-15, center+16):
            pair = bytearray([119, 43])
            pair[axis] = old
            memory[0x9B19:0x9B1B] = pair
            run(0xE020, 0xE047)
            restored = pair[:]
            restored[axis] += (old < center) - (old > center)
            assert writes == list(enumerate(restored, 0x9B19))
            back[old] = restored[axis]
            for delta in range(-15, 16):
                # Заполняем входные модули и признаки направления, как при допущенной проекции.
                memory[0xE372:0xE374] = bytes([abs(delta) if axis == 0 else 0, 0])
                memory[0xE375:0xE377] = bytes([abs(delta) if axis == 1 else 0, 0])
                memory[0xD9B7] = 128 if axis == 0 and delta < 0 else 0
                memory[0xD7C5] = 128 if axis == 1 and delta < 0 else 0
                memory[0x9B19:0x9B1B] = pair
                run(0xE36A, 0xE3C0)
                diff = center + delta - old
                result = pair[:]
                result[axis] += 0 if diff == -1 else diff // 2
                assert writes == list(enumerate(result, 0x9B19))
                follow[old, delta] = result[axis]
        # Любую уже полученную координату можно удержать выбором цели с той же координатой.
        while True:
            next_points = {follow[old, d] for old in points for d in range(-15, 16)}
            assert points <= next_points and {back[old] for old in points} <= next_points
            assert next_points == set(range(min(next_points), max(next_points)+1))
            if next_points == points:
                break
            points = next_points
            stages.append([min(points), max(points)])
        assert points == set(range(center-14, center+15))
        assert [hi-lo+1 for lo, hi in stages] == [1, 16, 24, 28, 29]
        axes.append(dict(center=center, follow_cases=len(follow), recenter_cases=len(back),
                         intervals_by_step=stages, closed_interval=stages[-1]))

    # В UpdateFrame между выбором страницы #11 и CALL #F094 доступен код CONTROL банка 1.
    action = {r['address']: r['operation'] for g in flow if g['name'] == 'Action' for r in g['instructions']}
    assert [action[pc] for pc in (0xAA9D, 0xAA9F, 0xAAA9)] == ['LD A,#11', 'CALL #AB1B', 'CALL #F094']
    entry, = (row for group in flow if group['name'] == 'Controls' for row in group['instructions']
              if row['address'] == 0xF094)
    assert entry['slot'] == 23 and entry['offset'] == 0x15B6
    origin = entries[23]['offset'] + entry['offset']
    memory[0xF094:0xF10D] = disk[origin:origin+0x79]
    assert memory[0xF094:0xF098].hex() == 'ed4b199b' and memory[0xF0EC] == 0xC9
    memory[0xBFFE:0xC000] = bytes([0xFF, 0x3F])
    positions, touched, changed = set(), set(), set()
    for x in range(105, 134):
        for y in range(29, 58):
            position = x + 256*y
            positions.add(position)
            memory[0x9B19:0x9B1B] = bytes([x, y])
            expected = bytearray(memory)
            plan = marker(expected, position)
            order = (0, 1, 2, 3, 8, 9, 10, 4, 5, 6, 7)
            cpu.registers[SP] = 0xBFFE
            run(0xF094, 0x3FFF)
            assert [addr for addr, value in writes] == [plan[i][0] for i in order]
            assert memory == expected and cpu.registers[SP] == 0xC000
            touched.update(addr for addr, mask in plan)
            changed.update(addr for addr, mask in plan if mask)
    assert len(positions) == 841 and all(0x8000 <= a < 0x8C00 for a in touched)
    expected = {0x8000 + 32*y + column for y in range(29, 68) for column in range(14, 18)}
    expected.update(0x8000 + 32*y + column for y in range(34, 63) for column in (13, 18))
    assert touched == changed == expected and len(touched) == 214
    # Обе копии полётного контекста лежат дальше последней строки буфера.
    assert touched.isdisjoint(range(0x983B, 0x983B+0x1E1))
    assert touched.isdisjoint(range(0x9BBD, 0x9BBD+0x1E1))
    assert touched.isdisjoint((0x9B19, 0x9B1A))
    return dict(axes=axes, positions=len(positions), marker_stores=len(positions)*11, bank=1,
                distinct_store_addresses=len(touched), distinct_nonzero_targets=len(changed),
                address_interval=[min(touched), max(touched)], rows=sorted({(a-0x8000)//32 for a in touched}),
                columns=sorted({a % 32 for a in touched}), no_aim_point_or_station_flight_context_writes=True,
                independent_signed_axes_required=True, full_game_target_reachability_proved=False,
                CPU_execution_scope='recenter_follow_prefixes_and_marker_separately_no_IRQ')


def inspect():
    flow_bytes = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    targets = {0x9B19, 0x9B1A, 0xDB19, 0xDB1A}
    sites, checked = [], 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None or operand[0] not in ('read', 'write'):
                continue
            mode, address, width = operand
            if targets.intersection((address+i)&65535 for i in range(width)):
                sites.append(dict(region=group['name'], PC=row['address'],
                                  operation=row['operation'], mode=mode))
    writers = [(s['region'], s['PC']) for s in sites if s['mode'] == 'write']
    assert writers == [('Action', 0xE044), ('Action', 0xE3BD)] and len(sites) == 9
    action = {r['address']:r for g in flow if g['name'] == 'Action' for r in g['instructions']}
    assert disk[entries[17]['offset']+0x3B19:entries[17]['offset']+0x3B1B] == bytes.fromhex('772b')
    recenter = [action[pc]['operation'] for pc in sorted(action) if 0xE020 <= pc <= 0xE044]
    assert recenter == ['LD A,#00','AND A','JR NZ,#E047','LD HL,(#9B19)',
        'LD A,L','SUB #77','NEG','JR Z,#E036','INC L','OR A','JP P,#E036',
        'DEC L','DEC L','LD A,H','SUB #2B','NEG','JR Z,#E044','INC H',
        'OR A','JP P,#E044','DEC H','DEC H','LD (#9B19),HL']
    tail = [action[pc]['operation'] for pc in sorted(action) if 0xE3A2 <= pc <= 0xE3BD]
    assert tail == ['LD HL,(#9B19)','LD A,L','SUB C','NEG','INC A','JR Z,#E3AD',
        'DEC A','SRA A','ADD A,L','LD L,A','LD A,H','SUB E','NEG','INC A',
        'JR Z,#E3B9','DEC A','SRA A','ADD A,H','LD H,A','LD (#9B19),HL']
    for pc, operation in {0xE37D:'CP #10', 0xE37F:'JP NC,#E40F',
            0xE383:'CP #10', 0xE385:'JP NC,#E40F',
            0xE392:'ADD A,#77', 0xE39F:'ADD A,#2B'}.items():
        assert action[pc]['operation'] == operation
    axes = []
    for center in (119, 43):
        first, last = center-15, center+15
        cases = 0
        for old in range(first, last+1):
            # Расчёт одного шага возврата внутри проверяемого интервала.
            recentered = old+(old < center)-(old > center)
            assert first <= recentered <= last
            for target in range(first, last+1):
                difference = (target-old)&255
                if difference == 255:
                    difference = 0
                signed = difference-256 if difference & 128 else difference
                updated = (old+(signed//2))&255
                assert first <= updated <= last
                cases += 1
        axes.append(dict(center=center, interval=[first,last], follow_pairs=cases,
                         recenter_inputs=last-first+1))
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instruction_positions_checked=checked, explicit_accesses=sites,
        upper_bank2_numeric_aliases_conservatively_included=True, axes=axes,
        marker_from_original_center=check_marker_positions(disk, entries, flow),
        initial_position_must_equal_original_center=True,
        only_original_recenter_and_follow_writers_and_valid_operands_required=True,
        indirect_block_stack_generated_and_modified_writers_excluded=False,
        all_game_lifetimes_or_absolute_writer_reachability_proved=False,
        CPU_execution=True, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/AimPointWriterBoundsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, explicit_accesses=len(result['explicit_accesses']),
                         axes=result['axes'])))
