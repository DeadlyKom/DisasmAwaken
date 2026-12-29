"""От двух порогов ScheduleSpawn до первой проверки AttackThreshold.

Документация: ../../../Docs/ActionSpawnSchedule.md#совместное-условие-двух-порогов
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterThreshold import FIELD, RETURN, ROOT, FieldMemory, prepare, run, seed_pairs
from CheckMusic import PC, SP, Simulator, get_registers
from CheckScreenUpdate import PortTrace, put
from ReferenceActionFoldedRandom import step
from skoolkit.simutils import A, IXh, IXl, R


def roll(state):
    result = step(state & 65535, state >> 16)
    return result['word'] + 65536 * result['fold']


def matched(state, channel):
    # Подбор отдельных состояний из последовательности одного начального R.
    # Одновременность использованных номеров шагов этой проверкой не доказана.
    for n in range(50000):
        first = roll(state)
        if channel == 4:
            # Для Z, Y и X нужны три последовательных слова от -1024 до +1023.
            if ((first + 1024) & 65535) < 2048:
                second = roll(first)
                if ((second + 1024) & 65535) < 2048 and ((roll(second) + 1024) & 65535) < 2048:
                    return n, state
        elif roll(first) & 255 == 255:
            return n, state
        state = first
    return None


def boot_profiles(sha):
    # У 256 входных R берём состояния после действительной начальной инициализации.
    boot = json.loads((ROOT / 'Tools/Disasm/Reports/ActionBootRandomCycleSeedsVerification.json').read_bytes())
    assert boot['passed'] and boot['actual_Z80_initialization_executed'] and boot['original_disk_sha256'] == sha
    assert boot['stream_order'] == list(range(15))
    assert [p['initial_R'] for p in boot['profiles']] == list(range(256))
    inputs = {}
    seen = set()
    relevant = 0
    for profile in boot['profiles']:
        source = profile['states'][0]
        while source not in seen:
            seen.add(source)
            result = roll(source)
            relevant += int((result >> 8) & 255 == 0x23)
            source = result
    assert (len(seen), relevant) == (807099, 3224)
    seen.clear()
    for profile in boot['profiles']:
        if len(inputs) == 256:
            break
        s = profile['states']
        near = matched(s[4], 4)
        target = matched(s[10], 10)
        if not (near and target):
            continue
        source = s[0]
        n = 0
        while source not in seen:
            seen.add(source)
            result = roll(source)
            if (result >> 8) & 255 == 0x23:
                low = result & 255
                # У класса 6 второй результат проверяется через (R AND H) OR L.
                # Для R со старшим битом 1 берём гарантированно ненулевой случай.
                if (roll(result) & 0x80FF) != 0:
                    inputs.setdefault(low, (source, near[1], target[1], profile['initial_R'], n, near[0], target[0]))
            source = result
            n += 1
    return inputs


def activate(banks, h, c, x, y, control):
    memory = FieldMemory(banks, 0x11)
    put(memory, 0x9BC1, [x & 255, x >> 8, y & 255, y >> 8, control])
    # Проверка подстановки всех трёх операндов без вмешательства после #DE0A.
    _, hits = run(memory, 0xDE0A, capture=(0xDE10, 0xAC5D, 0xACA7), pair=(h, c))
    assert hits == [0xDE10, 0xAC5D, 0xACA7] and memory.o7ffd == 16 and not memory.events
    limit = (0xE4, 0xE5, 0xE6, 0xFF, 0xE7)[h] - (c + 3) // 4
    saved = (0xE6, 0xF0, 0xFA, 0xE6, 0x36)[h] - (c + 1) // 2
    threshold = (0x73 if h == 4 else 0x37) + c
    assert memory[0x7B6B] == memory[0x6874] == memory[0x9BAA] == limit
    assert memory[0x79A4] == memory[0x9BAF] == saved
    assert memory[0x7DE4] == memory[0x9BB2] == threshold
    assert bytes(memory[0x7B60:0x7B62]) == bytes([0x3E, 0])
    assert bytes(memory[0x7A5D:0x7A64]) == bytes.fromhex('3A E4 7D B5 DD 77 11')
    # Условия входа в планировщик. Ближний путь при TemplateMode=1
    # передаёт сохранённое слово проверке по #799B.
    memory[0x7B59] = 1
    for axis in range(3):
        put(memory, 0x9B79 + 3 * axis, [0, 0])
    memory[0x9B83] = 1
    # Первый слот свободен, второй занят, за ним расположен маркер конца.
    put(memory, 0xA100, bytes([0, 128]) + bytes(62))
    memory[FIELD] = 0xA5
    put(memory, 0xA140, bytes(64))
    memory[0xA152] = 3
    put(memory, 0xA180, [128, 128])
    return memory.banks, limit, saved, threshold


def check_one(cpu, memory, banks, low, states, r, limit, saved, threshold):
    # Восстановление исходных банков перед очередным независимым опытом.
    assert memory.o7ffd == 16
    for bank, source in zip(memory.banks, banks, strict=True):
        bank[:] = source
    memory.events.clear()
    for address, value in zip((0xEBDE, 0xEBFF, 0xEBE7), states[:3], strict=True):
        put(memory, address, value.to_bytes(3, 'little'))
    seed, fold = states[0] & 65535, states[0] >> 16
    put(memory, 0xBFFE, [255, 63])
    regs = cpu.registers
    regs[:] = get_registers(dict(PC=0x7B58, SP=0xBFFE), None, False)
    regs[R] = r
    memory.cpu = cpu
    path = []
    # Общий вход, оба сравнения, исходные генераторы и настоящий диспетчер.
    for _ in range(2200):
        pc = regs[PC]
        if pc in (RETURN, 0x7B6F):
            break
        if pc in (0x794B, 0x7859, 0x799B, 0x79CC, 0x7A61, 0x64DF, 0x660E, 0x657F):
            path.append(pc)
        cpu.run()
    else:
        raise AssertionError((pc, path))
    memory.cpu = None
    first = step(seed, fold)
    assert first['word'] == 0x2300 + low
    if low >= limit:
        assert pc == 0x7B6F and regs[SP] == 0xBFFE and not path and not memory.events
        return 'primary'
    assert pc == RETURN and regs[SP] == 0xC000 and memory.o7ffd == 16
    assert bytes(memory[0x799C:0x799E]) == bytes([low, 0x23])
    assert path[:3] == [0x794B, 0x7859, 0x799B]
    if low < saved:
        assert len(path) == 3 and not memory.events and memory[FIELD] == 0xA5
        return 'rejected'
    kind = 6 if r & 1 else 0
    assert path[3:] == [0x79CC, 0x7A61, 0x64DF, 0x657F if kind else 0x660E]
    assert memory[0x7B61] == 5 + (low & 3)
    assert memory[0xA112] == kind and memory[0xA10A] == 2 and memory[0xA10B] == 26
    # Проверка трёх младших слов после деления знаковых координат на два.
    z = roll(states[1])
    y = roll(z)
    x = roll(y)
    coords = [(((v + 32768) & 65535) - 32768) // 2 for v in (x, y, z)]
    assert bytes(memory[0xA100:0xA106]) == b''.join(v.to_bytes(2, 'little', signed=True) for v in coords)
    assert memory.events == [('write', 0x7A61, threshold)]
    # Класс 6 дополнительно продвигает поток 0 при создании.
    before = step(first['word'], first['fold']) if kind else first
    assert bytes(memory[0xEBDE:0xEBE1]) == before['word'].to_bytes(2, 'little') + bytes([before['fold']])
    expected = step(before['word'], before['fold'])['word'] & 255
    # Внешний вход UpdateObjects. После завершения планировщика меняются
    # только возвратный адрес, SP и PC, вся запись и потоки остаются в игре.
    put(memory, 0xBFFE, [255, 63])
    regs[PC], regs[SP] = 0xF729, 0xBFFE
    memory.cpu = cpu
    reads = []
    for _ in range(12000):
        pc = regs[PC]
        if pc == 0xF735 and regs[IXh] * 256 + regs[IXl] == 0xA100:
            break
        if pc in (0xF138, 0x62C7, 0xF212, 0xF217, 0xF222):
            reads.append(pc)
        if pc == 0xF212:
            assert regs[A] == expected and memory[0xA10A] == 0x11
        cpu.run()
    else:
        raise AssertionError((pc, reads))
    memory.cpu = None
    assert regs[SP] == 0xBFFE and memory.o7ffd == 16
    assert memory.events == [('write', 0x7A61, threshold), ('read', 0xF212, threshold)]
    assert reads == [0xF138, 0x62C7, 0xF212, 0xF217 if expected < threshold else 0xF222]
    return 'attack' if expected < threshold else 'equal' if expected == threshold else 'above'


def check_bias(cpu, memory, banks, inputs, limit, saved, threshold):
    # До пересчёта интервал пуст. Проверяем последний отказ и первый допуск
    # по максимуму, не меняя основание, младший предел и порог атаки.
    boundary = 28 + saved - limit
    assert 28 <= boundary <= 48
    outcomes = []
    for maximum in (boundary - 1, boundary):
        before = FieldMemory(banks, 16)
        put(before, 0x9B6F, [0, 0, maximum, 0, 0, 0, 0, 0, 0])
        _, hits = run(before, 0x67F5, (0x688A,), capture=(0x686C, 0x6879))
        assert hits == ([0x686C] if maximum == 27 else [0x686C, 0x6879])
        assert before[0x7B6B] == saved + int(maximum == boundary)
        assert (before[0x6874], before[0x79A4], before[0x7DE4]) == (limit, saved, threshold)
        for r in (128, 129):
            result = check_one(cpu, memory, before.banks, saved, inputs[saved], r,
                               before[0x7B6B], saved, threshold)
            assert (result == 'primary') == (maximum < boundary)
            assert result != 'rejected'
            outcomes.append(result)
    return [boundary, *outcomes]


def main():
    banks, source = prepare()
    inputs = boot_profiles(source['disk_sha256'])
    assert set(inputs) == set(range(256))
    memory = FieldMemory(banks, 16)
    cpu = Simulator(memory)
    cpu.set_tracer(PortTrace(cpu))
    counts = {0: Counter(), 6: Counter()}
    widths = [0] * 5
    rows = []
    boundaries = []
    for (h, c), seeds in sorted(seed_pairs().items()):
        active, limit, saved, threshold = activate(banks, h, c, *seeds)
        width = max(0, limit - saved)
        widths[h] += width
        if not width:
            boundaries.append([h, c, *check_bias(cpu, memory, active, inputs, limit, saved, threshold)])
        rows.append([h, c, limit, saved, threshold, width])
        for r, kind in ((128, 0), (129, 6)):
            results = Counter(check_one(cpu, memory, active, low, inputs[low], r, limit, saved, threshold)
                              for low in range(256))
            assert results['primary'] == 256 - limit and results['rejected'] == min(limit, saved)
            assert results['attack'] + results['equal'] + results['above'] == width
            counts[kind].update(results)
    assert widths == [6, 0, 0, 428, 2860] and len(rows) == 80
    pairs = sum(row[-1] > 0 for row in rows)
    assert pairs == 37 and all(s.total() == 20480 and s['attack'] and s['above'] for s in counts.values())
    assert len(boundaries) == 43
    bias_counts = Counter(outcome for row in boundaries for outcome in row[3:])
    assert bias_counts == dict(primary=86, above=66, attack=18, equal=2)
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=source['disk_sha256'], distinct_stream0_states=807099, next_high_23=3224,
                  boot_R_used=sorted({v[3] for v in inputs.values()}), concurrent_stream_positions_proved=False,
                  witness_columns=['low', 'boot_R', 'steps0', 'steps4', 'steps10'],
                  witnesses=[[low, *inputs[low][3:]] for low in range(256)],
                  prepared_stream_states_per_low_used_on_CPU=1, initial_R=[128, 129],
                  columns=['H', 'C', 'SpawnLowLimit', 'SavedLowLimit', 'AttackThreshold', 'width'],
                  pairs=rows, pairs_with_overlap=pairs, accepted_by_group_per_R=widths,
                  scenarios=sum(s.total() for s in counts.values()), outcomes_by_R_class=counts,
                  observed_writes_and_reads=2 * sum(widths), writer=0x7A61, reader=0xF212,
                  primary_stopped_before_slot_search=True, prepared_near_station_and_list=True,
                  bias_columns=['H', 'C', 'minimum', 'previous_0', 'previous_6', 'minimum_0', 'minimum_6'],
                  bias_boundaries=boundaries, bias_counts=bias_counts, bias_scenarios=bias_counts.total(),
                  bias_entry=0x67F5, bias_end=0x688A, IRQ_execution=False, full_flight=False,
                  assembly_executed=False, native_execution=False)
    print(counts)
    path = ROOT / 'Tools/Disasm/Reports/ActionScheduledThresholdVerification.json'
    path.write_bytes((json.dumps(report, indent=2) + '\n').encode())


if __name__ == '__main__':
    main()
