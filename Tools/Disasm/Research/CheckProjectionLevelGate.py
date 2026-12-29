"""Общий параметр уровня и отсечения от слов координат до E299, E40F либо E0E2.

Документация: ../../../Docs/ActionProjectionClip.md#уровень-объекта-и-допуски-обеих-осей
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckMusic import Simulator, get_registers, PC, SP
from CheckOpenFieldFlight import DISK, REPORTS, payload
from CheckScreenUpdate import PortTrace
from skoolkit.simutils import B, C, D, H


def level(x, y, z):
    # Модули берутся после извлечения старших байтов, в том числе при x=-1.
    peak = max(abs(a >> 8) for a in (x, y, z))
    return max(0, 15 - (peak >> 1))


def extents(c):
    def square(i):
        return min(i, 255-i)**2 // 127
    assert 0 <= c <= 15
    return tuple(square(k - c//2 + c) - square(k - c//2) for k in (36, 33))


def gate(x, y, z, size, scale):
    if z < 0:
        return 'negative'
    if z + size*scale >= 32768:
        return 'depth'
    for axis, value, shift, diff in zip('XY', (x, y), (1, 2), extents(level(x, y, z)), strict=True):
        limit = (z >> shift) + 2*scale*diff
        if value < -limit:
            return axis+'-'
        if value > limit:
            return axis+'+'
    return 'pass'


def pair(r, i):
    return 256*r[i] + r[i+1]


def inspect():
    flat = flat_action()
    assert bytes(flat[0x8000:]) == payload(17)[0x2000:]
    table = flat[0x9800:0x9900]
    assert list(table) == [min(i, 255-i)**2//127 for i in range(256)]
    assert tuple(map(max, zip(*(extents(c) for c in range(16))))) == (9, 8)
    b = [bytearray(16384) for _ in range(8)]
    b[5][:], b[2][:], b[0][:] = flat[0x4000:0x8000], flat[0x8000:0xC000], flat[0xC000:]
    data = payload(24)
    b[4][:len(data)] = data
    m = RecordedBanks(banks=b, out7ffd=16)
    cpu = Simulator(m)
    r = cpu.registers
    paths, columns, variants, special = Counter(), Counter(), Counter(), Counter()
    levels, levels_with_higher_prior, axis_read, pointers = set(), set(), set(), set()
    exits = (0xE0E2, 0xE299, 0xE40F, 0xDCE3)

    def word(a, value):
        m[a], m[a+1] = value & 255, (value >> 8) & 255

    def check(index, x, y, z, old, path, skip):
        assert all(-32768 <= a <= 32767 for a in (x, y, z))
        m.out7ffd(16)
        address = 0x9E00 + index
        pointer = m[address] + 256*m[address+1]
        offset = pointer - 0xC000
        size, exponent = data[offset:offset+2]
        assert 1 <= exponent <= 5
        scale = 1 << (exponent-1)
        record = 0xA100
        word(0xE4A7, 0xBFFC)
        for addr, value in zip((0xD9B6, 0xD7C4, 0xD7A2), (x, y, z), strict=True):
            word(addr, value)
        # Отдельные исходы по расстоянию и классу. Слова входа и результата задаются на границе преобразования.
        word(0xAF48, 0x3000 if path == 'distance' else -1 if path == 'target_minus_one' else 0)
        word(0xAF56, 0)
        word(0xAF69, 0)
        m[0xE507] = int(path == 'inhibited')
        m[record+18] = dict(ignored=17, second=20, transfer=18, target_minus_one=18).get(path, 0)
        m[0x6F59], m[0xED83] = skip, old
        m[0x9B8E] = (index-2) & 255 if 0 <= z < 0x1F00 else index
        r[:] = get_registers({'SP': record+32, 'PC': 0xE15C, '^HL': record, 'AF': 0xA55A}, None, False)
        tracer = PortTrace(cpu)
        cpu.set_tracer(tracer)
        c = level(x, y, z)
        ex, ey = (k*scale for k in extents(c))
        passed = []
        for _ in range(360):
            pc = r[PC]
            if pc in exits:
                break
            if pc in (0xE196, 0xE1B6, 0xE1B9, 0xE1D1, 0xE213, 0xE257):
                assert r[C] == c and r[B] == ((y >> 8) & 255 if pc != 0xE257 else (x >> 8) & 255)
                passed.append(pc)
            if pc == 0xE506:
                passed.append(pc)
            if pc == 0xE1B9:
                assert pair(r, H) == size + 256*exponent
            if pc == 0xE213:
                assert pair(r, D) == size*scale and r[SP] == 0xBFFC
            if pc in (0xE238, 0xE271):
                assert pair(r, H) == (ex if pc == 0xE238 else ey)
                axis_read.add((index, c, pc))
            cpu.run()
        else:
            raise AssertionError((hex(r[PC]), x, y, z))
        assert m.banks[0][0x2D83] == max(c, old)
        # У TARGET граница 1. После деления пополам HL=0 и Carry=1.
        # Нуль даёт FFFF при SBC, а при Input0=-1 команда ADC даёт нуль с переносом.
        tiny = size*scale == 1
        assert tiny == (index in (188, 190))
        dispatched = z >= 0 and path != 'distance' and (not tiny or path == 'target_minus_one')
        transfer = dispatched and path in ('transfer', 'target_minus_one')
        assert (0xE506 in passed) == dispatched, (index, path, z, passed)
        assert (0xE196 in passed) and (0xE213 in passed) == (z >= 0 and not transfer)
        if tiny and path in ('transfer', 'target_minus_one'):
            special['minus_one' if dispatched else 'zero'] += 1
        if z < 0:
            assert pc == 0xE0E2 and not tracer.writes
            paths['negative'] += 1
            return
        assert m[0x9B8E] == index and tracer.writes[:2] == [(0x7FFD, 0x14), (0x7FFD, 0x10)]
        if transfer:
            assert pc == 0xDCE3 and m.o7ffd == 17
            paths['station'] += 1
            return
        assert m.o7ffd == 16 and r[SP] == 0xBFFC
        outcome = gate(x, y, z, size, scale)
        expected = (0xE40F if skip else 0xE299) if outcome == 'pass' else 0xE0E2
        assert pc == expected, (x, y, z, size, scale, c, outcome, hex(pc))
        assert (0xE257 in passed) == (outcome in ('Y-', 'Y+', 'pass'))
        paths[outcome] += 1
        columns[c] += 1
        variants[path if dispatched else 'outside'] += 1
        levels.add((index, c))
        pointers.add(pointer)
        if old > c:
            levels_with_higher_prior.add((index, c))

    for index in range(0, 256, 2):
        addr = flat[0x9E00+index]+256*flat[0x9E01+index]-0xC000
        size, h = data[addr:addr+2]
        scale = 1 << (h-1)
        # На каждой из 128 записей независимо меняются уровень объекта и старый максимум.
        for c in range(16):
            z = 512*(15-c)
            for path, old in (('distance', 0), ('ignored', 255)):
                check(index, 0, 0, z, old, path, c & 1)
            # На границе и в одном шаге за ней. Для каждой оси проверяются оба знака.
            for axis, width in enumerate(extents(c)):
                limit = (z >> (1+axis)) + 2*width*scale
                for sign in (-1, 1):
                    for d in (0, 1):
                        v = (limit+d)*sign
                        check(index, v if axis == 0 else 0, v if axis == 1 else 0, z,
                              7, 'inhibited' if d else 'second', index)
        for z in (0x1EFF, 0x1F00, 32767-size*scale, 32768-size*scale, 32767, -32768, -1):
            check(index, 0, 0, z, 9, 'distance', 0)
        check(index, 0, 0, 1024, 10, 'reverse', 0)
        check(index, 0, 0, 4096, 0, 'transfer', 0)
        if size*scale == 1:
            check(index, 0, 0, 4096, 0, 'target_minus_one', 0)
    # Для старшего байта каждой компоненты берём весь диапазон и край младшего байта.
    for i in range(3):
        for high in range(-128, 128):
            for low in (0, 255):
                values = [0, 0, 0]
                values[i] = high*256+low
                check(236, *values, 5, 'distance', 0)
    assert levels == levels_with_higher_prior and len(levels) == 2048 and len(axis_read) == 4096
    assert len(pointers) == 95
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                entry=0xE15C, cases=paths.total(), outcomes=dict(paths), normal_return_paths=dict(variants),
                pointer_indices=128, packet_count=len(pointers), index_level_pairs=len(levels),
                index_level_pairs_with_higher_old_maximum=len(levels_with_higher_prior),
                distinct_axis_evaluations=len(axis_read), by_level=dict(columns),
                extent_multipliers=[extents(c) for c in range(16)],
                target_class_0x12_test_inputs=dict(special),
                signed_word_coordinates_prepared=True, original_table_required=True,
                interrupts=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS/'ProjectionLevelGateVerification.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print(result['cases'], result['outcomes'], result['normal_return_paths'])
