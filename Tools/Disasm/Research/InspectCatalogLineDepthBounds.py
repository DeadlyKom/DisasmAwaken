"""Достаточные границы глубины для каждой полилинии исходного каталога.

Документация: ../../../Docs/ActionPerspective.md#достаточная-глубина-для-линий-каталога
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from ActionModelPhysicalData import model_name, model_path, parse, verify_bound_mantissa
from CheckActionParameterActivation import flat_action
from CheckOpenFieldFlight import DISK, REPORTS, ROOT, payload
from CheckProjectionLevelGate import extents, gate, level
from InspectSt11LineBounds import inspect as inspect_clipping
from PreviewVertexProductsOracle import general
from ReferenceActionVertexGroup import group


def radius_limits(scale):
    # При минимальном локальном Z=-128 база не больше D+128*S.
    # Поправка нормализации не больше 255, дополнение может дать ещё одну единицу.
    additions = tuple(max(v) for v in zip(*(extents(c) for c in range(16))))
    assert additions == (9, 8)
    copies = [128 + (128 >> j) + 2*t for j, t in enumerate(additions, 1)]
    assert copies == [210, 176]
    depth = 1
    while True:
        dx, dy = [(256 >> j) + (256*scale*b + 255)//depth + 1 for j, b in enumerate(copies, 1)]
        if max(dx, dy) < 16384:
            break
        depth += 1
    # Проверяем и отдельно более удобное условие на Z до вычисления конкретных вершин.
    assert all(extents(i)[j] <= extents(i+1)[j] for j in (0, 1) for i in range(15))
    first = None
    maximum = [0, 0]
    for z in range(32767, 128*scale, -1):
        d = z-128*scale
        correction = extents(level(0, 0, z))
        pair = [(256*((z >> j) + scale*(128+2*t)) + 255)//d + 1
                for j, t in enumerate(correction, 1)]
        if max(pair) >= 16384:
            break
        first = z
        maximum = [max(a, b) for a, b in zip(maximum, pair)]
    assert first is not None and first <= depth + 128*scale
    ax, ay = max(dx, maximum[0]), max(dy, maximum[1])
    limit = (ay+48)*2*ax + (ax+128)*2*ay
    assert 2*max(ax, ay) < 32768 and limit < 2**31
    return dict(scale=scale, both_endpoint_depth_at_least=depth, radii_at_depth=[dx, dy],
                common_base_at_least=first, radii_for_base=maximum,
                signed_product_difference_limit=limit)


def example(packet, proof):
    # Восстанавливаем каждую локальную вершину из исходной группы. У двенадцатой D=3.
    matrix = ((0, 129, 0), (0, 0, 127), (127, 0, 0))
    base = (1747, 65, 396)
    assert gate(396, 65, 1747, packet['bound_mantissa'], 16) == 'pass'
    vertices = []
    for block in packet['fixed_groups']:
        words, thirds = general(matrix, block['components'])
        rows = group(words, thirds, block['mask'], base, 5, 4, ((0, 0), 0, 0, 0))
        for (word, third), (_, result) in zip(rows['vertices'], rows['points'], strict=True):
            assert result['reason'] == 'accepted'
            local = [(u+128) % 256 - 128 for u in (third, word & 255, word >> 8)]
            before = [a+16*b for a, b in zip(base, local)]
            assert result['depth'] == before[0]
            vertices.append(dict(local=local, before=before, first=result['first'], second=result['second']))
    assert len(vertices) == 18
    chosen = [vertices[i] for i in (12, 15)]
    assert [p['before'] for p in chosen] == [[3, 49, 380], [867, 65, -1156]]
    for p, raw in zip(chosen, proof['projection'], strict=True):
        assert p['second'].to_bytes(2, 'little')+p['first'].to_bytes(2, 'little') == bytes.fromhex(raw)[:4]
    dx = chosen[0]['second'] - (chosen[1]['second']-65536)
    assert dx == 32768
    return dict(accepted=len(vertices), order=['depth', 'first', 'second'], edge=chosen, dx=dx)


def inspect():
    dependencies = {}
    def load(name):
        data = (REPORTS/(name+'.json')).read_bytes()
        dependencies[name] = sha256(data).hexdigest()
        report = json.loads(data)
        assert report['passed']
        return report

    gate_report = load('ProjectionLevelGateVerification')
    proof = load('St11OccupiedNodeRasterVerification')
    for report, name in ((gate_report, 'CheckProjectionLevelGate'), (proof, 'CheckSt11OccupiedNodeRaster')):
        assert report['original_disk_sha256'] == sha256(DISK).hexdigest()
        assert report['source_sha256'] == sha256(Path(__file__).with_name(name+'.py').read_bytes()).hexdigest()
    assert [list(extents(c)) for c in range(16)] == gate_report['extent_multipliers']
    clipped = load('St11LineBoundsInspection')
    # Из прежнего доказательства используем граф отсечения и растеризацию, без ограничения на матрицу.
    assert json.loads(json.dumps(inspect_clipping())) == clipped
    assert clipped['case_entries'] == 81 and clipped['linear_pixel_address_range'] == [0x8000, 0x8BFF]
    data, flat = payload(24), flat_action()
    models = load('ActionModelPacketsVerification')['packets']
    catalog, counts = [], Counter()
    for packet in models:
        start = packet['offset']
        raw = data[start:packet['end']]
        assert raw == parse((ROOT/model_path(start)).read_text('utf-8'))[0]
        assert raw[0] == packet['bound_mantissa'] and raw[1] == packet['scale_exponent']
        assert verify_bound_mantissa(raw) == len(packet['fixed_groups'])
        for i in packet['pointer_indices']:
            assert int.from_bytes(flat[0x9E00+i:0x9E02+i], 'little') == 0xC000+start
        lines = [r for r in packet['records'] if r['kind'] == 'line']
        if not lines:
            continue
        vertex_count = sum(block['mask'].bit_count() for block in packet['fixed_groups'])
        for r in lines:
            i = r['offset']
            assert data[i:i+1+r['count']] == bytes([r['header'], *r['indices']])
            assert all(v % 5 == 0 and v//5 < vertex_count for v in r['indices'])
        scale = 1 << (raw[1]-1)
        count = sum(r['count']-1 for r in lines)
        counts[scale] += count
        catalog.append(dict(name=model_name(start), offset=start, indices=packet['pointer_indices'],
                            scale=scale, lines=len(lines), edges=count))
    assert len(catalog) == 18 and counts.total() == 101 and sum(p['lines'] for p in catalog) == 63
    assert sum(len(p['indices']) for p in catalog) == 26
    limits = [radius_limits(s) for s in sorted(counts)]
    assert [(p['scale'], p['both_endpoint_depth_at_least'], p['common_base_at_least'])
            for p in limits] == [(1, 4, 132), (2, 7, 263), (16, 53, 2100)]
    st11, = [m for m in models if m['offset'] == 0x2152]
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(),
                source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), inputs=dependencies,
                limits=limits, packets=catalog, edges_by_scale=dict(counts),
                close_edge=example(st11, proof), original_projection_gate_required=True,
                same_base_and_scale_required=True, accepted_endpoints_required=True,
                clip_paths=clipped['case_proof'], block_code=1, original_line_masks_required=True,
                other_paths_and_polygon_fill_covered=False, native_execution=False,
                CPU_executed=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS/'CatalogLineDepthBoundsInspection.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print(result['edges_by_scale'], result['limits'])
