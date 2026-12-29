"""Верхняя граница строки для всех баз линейных рёбер St11 при одной матрице.

Документация: ../../../Docs/ActionPerspective.md#границы-всех-баз-линейных-рёбер-st11
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from itertools import product
import json

from CheckActionClipCasePaths import adapted, decisions
from CheckActionParameterActivation import flat_action
from CheckOpenFieldFlight import DISK, ROOT, REPORTS
from InspectZ80 import decoder
from PreviewVertexProductsOracle import general
from ReferenceActionVertexGroup import group


def paths(flat, read):
    # Каждый вход берётся из исходных страниц, затем заново строятся все цепочки от его адреса.
    instructions = {i.address: dict(address=i.address, operation=i.operation, hex=i.bytes.hex())
                    for i in decoder(flat).disassemble(0xC07A, 0xC477, 'h')}
    expand = adapted(decisions.expand)
    codes = (0, 1, 2, 4, 5, 6, 8, 9, 10)
    result = []
    for a, b in product(codes, repeat=2):
        index = 16*a+b
        pc = flat[0xCF00+index] + 256*flat[0xD000+index]
        result.append(dict(first=a, second=b, entry=pc, paths=expand(pc, instructions)))
    stored = read('ActionClipDecisionPaths')['cases']
    assert json.loads(json.dumps(result)) == sorted(stored, key=lambda c: (c['first'], c['second']))
    return stored


def certify(cases):
    """Знак D=(B-y0)dx-(X-x0)dy для выбранной вертикальной границы X."""
    totals = Counter()
    for case in cases:
        a, b = case['first'], case['second']
        for path in case['paths']:
            totals[path['exit']] += 1
            if path['exit'] != 'normal':
                assert not any(action[0] in ('intersection', 'second') for action in path['actions'])
                continue
            signs = {}
            for test, condition, taken in path['conditions']:
                if test[0] == 'product':
                    assert condition in ('M', 'P')
                    key = tuple(test[1:])
                    negative = (condition == 'M') == taken
                    assert signs.setdefault(key, negative) == negative
            for kind, *args in path['actions']:
                if kind in ('corner', 'mark'):
                    # BlockCode=1 запрещает вывод угла.
                    continue
                if kind == 'second':
                    assert b == 0
                    totals['inside_second'] += 1
                    continue
                assert kind == 'intersection'
                side, = args
                side_bit = {'Top': 8, 'Bottom': 4, 'Left': 2, 'Right': 1}[side]
                # Граница лежит между концами, хотя бы один из них строго снаружи.
                assert bool(a & side_bit) != bool(b & side_bit)
                totals[side] += 1
                if side in ('Top', 'Bottom'):
                    continue
                positive_dx = bool(a & 2 or b & 1)
                assert positive_dx != bool(a & 1 or b & 2)
                for flag, bound, must_be_negative in ((8, 'Top', positive_dx), (4, 'Bottom', not positive_dx)):
                    if not ((a | b) & flag):
                        # Оба конца уже в нужной полуплоскости.
                        totals['endpoints'] += 1
                    elif signs.get((bound, side)) == must_be_negative:
                        totals['same_side'] += 1
                    else:
                        # Первый конец был за двумя границами. Дальняя точка между проверенной и концом.
                        other, other_bit = ('Right', 1) if side == 'Left' else ('Left', 2)
                        assert a & flag and a & other_bit and not b & flag
                        assert signs[bound, other] == must_be_negative
                        totals['monotone'] += 1
    assert totals['same_side'] + totals['monotone'] + totals['endpoints'] == 2*(totals['Left']+totals['Right'])
    return dict(totals)


def original_model(read, source):
    packet, = [r for r in read('ActionModelPacketsVerification')['packets'] if r['offset'] == 0x2152]
    prior = read('St11DepthDomainVerification')
    assert prior['original_disk_sha256'] == sha256(DISK).hexdigest() and prior['passed']
    assert packet['scale_exponent'] == source[0x2153] == 5
    coefficients = ((90, 166, 0), (90, 90, 0), (0, 0, 127))
    vertices = []
    for record in packet['fixed_groups']:
        offset = record['offset']
        assert source[offset:offset+4] == bytes([record['mask'], *record['components']])
        words, depths = general(coefficients, record['components'])
        generated = group(words, depths, record['mask'], (472, 0, 0), 5, 4, ((0, 0), 0, 0, 0))
        vertices.extend([depth, packed & 255, packed >> 8] for packed, depth in generated['vertices'])
    assert vertices == prior['local_vertices'] and len(vertices) == 18
    edges = []
    for row in packet['records']:
        offset = row['offset']
        assert source[offset:offset+1+row['count']] == bytes([row['header'], *row['indices']])
        if row['kind'] == 'line':
            assert all(i % 5 == 0 and i < 5*len(vertices) for i in row['indices'])
            edges.extend((a//5, b//5) for a, b in zip(row['indices'], row['indices'][1:]))
    assert len(edges) == 12
    return [tuple((b if b < 128 else b-256)*16 for b in row) for row in vertices], edges


def bound(vertices, edges):
    used = sorted({index for edge in edges for index in edge})
    nearest = min(range(len(vertices)), key=lambda i: vertices[i][0])
    assert nearest == 7 and vertices[nearest] == (-464, 400, -384)
    depths = [z for z in range(65536) if all(0 < ((z+v[0]) & 65535) < 32768 for v in vertices)]
    assert depths == list(range(465, 32304))
    extremes = {}
    for axis, name in ((1, 'First'), (2, 'Second')):
        best = (0, 0, 0)
        for i in used:
            # Модуль знакового слова есть кратчайшее расстояние до нуля по кольцу.
            distance = abs(vertices[i][axis] - vertices[nearest][axis])
            for z in depths:
                cap = min(32768, 128*(z-464)-1+distance)
                # Запас в 255 покрывает поправку нормализации, единица учитывает дополнение частного.
                limit = (256*cap + 255)//(z+vertices[i][0]) + 1
                best = max(best, (limit, z, i))
        extremes[name] = dict(radius=best[0], depth=best[1], vertex=best[2])
    dy = extremes['First']['radius']
    dx = extremes['Second']['radius']
    assert dy + 48 < 32768 and dx + 128 < 32768 and max(2*dx, 2*dy) < 32768
    # Обе разности исходных произведений укладываются в знаковое двойное слово.
    determinant_limit = (dy+48)*(2*dx) + (dx+128)*(2*dy)
    assert determinant_limit < 2**31
    return dict(vertices=used, ordered_edges=edges, required_vertex=nearest,
                possible_depth_bases_before_axis_checks=[depths[0], depths[-1]], depth_count=len(depths),
                centres=[48, 128], bounds=extremes, max_abs_product_difference=determinant_limit,
                vertical_division_quotient_bound=2*dy, horizontal_division_quotient_bound=2*dx)


def line_steps(flat):
    # Каждое ядро совершает ровно major шагов по длинной оси.
    # При заёме SUB E добавляется D, после чего меняется короткая координата.
    slopes = Counter()
    for dx, dy in product(range(256), range(96)):
        if not (dx or dy):
            # Вход DDF0 исключает совпавшие концы до установки временного SP.
            continue
        steep = dx < dy
        major, minor = (dy, dx) if steep else (dx, dy)
        error, corrections = major//2, 0
        for _ in range(major):
            borrow = error < minor
            error = (error-minor) & 255
            if borrow:
                error = (error+major) & 255
                corrections += 1
            assert 0 <= error < major
        assert corrections == minor and error == major//2
        slopes['steep' if steep else 'shallow'] += 1

    # Один шаг X в обе стороны, восемь возможных остатков номера строки.
    # В режиме AND инверсная маска сочетается с противоположным условием JR.
    transitions = crossings = 0
    for inverse, row, x, direction in product((0, 1), range(8), range(256), (-1, 1)):
        target = x+direction
        if not 0 <= target < 256:
            continue
        table = 0xE018 if inverse else 0xE010
        mask = flat[table + x%8]
        if direction == 1:
            carry = mask & 1
            rotated = (mask >> 1) | (carry << 7)
        else:
            carry = mask >> 7
            rotated = ((mask << 1) & 255) | carry
        assert rotated == flat[table + target%8]
        cross = carry ^ inverse
        low = row*32 + x//8
        assert low + direction*cross == row*32 + target//8
        transitions += 1
        crossings += cross
    assert sum(slopes.values()) == 256*96-1
    return dict(**slopes, mask_steps=transitions, byte_changes=crossings)


def inspect():
    dependencies = {}
    def read(name):
        data = (REPORTS/(name+'.json')).read_bytes()
        dependencies[name] = sha256(data).hexdigest()
        return json.loads(data)

    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest() == manifest['sha256']
    files = {entry['slot']: entry for entry in manifest['entries']}
    def original(slot):
        entry = files[slot]
        data = DISK[entry['offset']:entry['offset']+entry['allocated_length']]
        assert sha256(data).hexdigest() == entry['sectors_sha256']
        return data

    flat = flat_action()
    assert bytes(flat[0xC000:]) == original(17)[0x6000:0xA000]
    boundaries = [(0xC07A, 0xC6F4), (0xC941, 0xC99B), (0xD7A0, 0xDD23), (0xDDF0, 0xDEF0)]
    instructions = {i['address']: i for region in read('ControlFlow') if region['name'] == 'Action'
                    for i in region['instructions'] if any(lo <= i['address'] < hi for lo, hi in boundaries)}
    for pc, row in instructions.items():
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 17 and row['offset'] == pc-0x6000 and bytes(flat[pc:pc+len(raw)]) == raw
    assert [instructions[pc]['operation'] for pc in (0xC94B, 0xC998, 0xDCD3, 0xDD03, 0xDD08, 0xDD20,
                                                     0xDDFA, 0xDE00)] == [
        'JR NZ,#C974', 'CP #04', 'CALL #DDF0', 'CALL #C941', 'JR NZ,#DCD6', 'JP #DCD3', 'RET Z', 'LD SP,#0020']
    vertices, edges = original_model(read, original(24))
    cases = paths(flat, read)
    counts = certify(cases)
    return dict(passed=True, original_disk_sha256=manifest['sha256'], inputs=dependencies,
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_instructions=len(instructions), original_groups=6, model=0x2152,
                case_entries=len(cases), case_proof=counts, projection=bound(vertices, edges),
                raster=line_steps(flat), ordered_First_bounds=[0, 95],
                linear_pixel_address_range=[0x8000, 0x8BFF],
                assumptions=['fixed matrix and scale of St11DepthDomainVerification',
                    'all vertices admitted with a common three-word base and valid region codes',
                    'original clip dispatch, arithmetic and branch at C94B, BlockCode=1',
                    'original line entry DDF0 and matching AND, OR or XOR mask profile'],
                all_base_words_conditionally_covered=True, other_orientations=False,
                polygon_fill_covered=False, live_queue_reachability_proved=False,
                CPU_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    (REPORTS/'St11LineBoundsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(report['projection']['bounds'], report['case_proof'], report['raster'])
