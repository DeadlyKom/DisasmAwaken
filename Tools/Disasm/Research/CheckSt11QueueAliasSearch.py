"""Поиск полного St11 для проверки наложения растеризации на узлы очереди.

Документация: ../../../Docs/ActionPerspective.md#поиск-пересечения-на-полном-st11
"""
import json
from hashlib import sha256

from CheckActionParameterActivation import ROOT, flat_action
from CheckMusic import get_registers
from CheckActionVertexCodes import code
from ReferenceActionPerspective import project
from ReferenceActionFaceOrientation import multiply
from CheckSignedDivision import expected as divide
from ReferenceActionClipping import Clipping
from InspectZ80 import decoder
from PreviewVertexProductsOracle import general
from ReferenceActionVertexGroup import group


def search():
    reports = ROOT / 'Tools/Disasm/Reports'
    domain = json.loads((reports / 'St11DepthDomainVerification.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert domain['passed'] and sha256(disk).hexdigest() == domain['original_disk_sha256']
    vertices, terms = domain['local_vertices'], domain['scaled_depth_terms']
    packets = json.loads((reports / 'ActionModelPacketsVerification.json').read_bytes())
    packet = next(row for row in packets['packets'] if row['offset'] == 0x2152)
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(row for row in manifest['entries'] if row['slot'] == 24)
    source = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    assert sha256(source).hexdigest() == entry['sectors_sha256']
    restored = []
    # Сопоставление используемых метаданных и локальных вершин с исходными группами OBJECT3D.
    for record in packet['fixed_groups']:
        offset = record['offset']
        assert source[offset:offset + 4] == bytes([record['mask'], *record['components']])
        words, depths = general(domain['coefficients'], record['components'])
        result = group(words, depths, record['mask'], (472, 0, 0), 5, 4, ((0, 0), 0, 0, 0))
        restored.extend([depth, packed & 255, packed >> 8] for packed, depth in result['vertices'])
    assert restored == vertices and source[0x2153] == domain['exponent'] == 5
    for record in packet['records']:
        offset = record['offset']
        assert source[offset:offset + 1 + record['count']] == bytes([record['header'], *record['indices']])
    edges = [(a // 5, b // 5) for row in packet['records'] if row['kind'] == 'line'
             for a, b in zip(row['indices'], row['indices'][1:])]
    flat = flat_action()
    banks = [bytearray([0xA0 + i] * 0x4000) for i in range(8)]
    for bank, start in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = bytes(flat[start:start + 0x4000])
    ops = {i.address: dict(operation=i.operation, hex=i.bytes.hex())
           for i in decoder(flat).disassemble(0xC07A, 0xC477, 'h')}
    counts = dict(prepared_bases=0, admitted_bases=0, suspicious_intersections=0,
                  accepted_clipped_edges=0)
    first_rejected = None
    depths = (721, 722, 736, 768, 800, 896, 1024, 1536)
    # Поиск около проекционных границ и мест оборачивания второй оси, без замены исходных вершин.
    for depth in depths:
        firsts = sorted({(-((v[1] if v[1] < 128 else v[1] - 256) * 16)
                         + (y - 48) * (depth + term) // 256 + delta) & 65535
                        for v, term in zip(vertices, terms)
                        for y in (0, 48, 95, 120, 127) for delta in (-1, 0, 1)})
        seconds = sorted({(32768 - ((v[2] if v[2] < 128 else v[2] - 256) * 16) + delta) & 65535
                          for v in vertices for delta in (-1, 0, 1)})
        for first in firsts:
            for second in seconds:
                counts['prepared_bases'] += 1
                points = [project(tuple(v), (depth, first, second), 5, 0x8E04, (0, 0), 0)
                          for v in vertices]
                if any(p['reason'] != 'accepted' or p['second'] >> 8 == 128 for p in points):
                    continue
                counts['admitted_bases'] += 1
                for i, j in edges:
                    x1, y1 = points[i]['second'], points[i]['first']
                    x2, y2 = points[j]['second'], points[j]['first']
                    c1, c2 = code(x1, y1)[1], code(x2, y2)[1]
                    if (~(c1 | c2)) & 240:
                        continue
                    intersections = []
                    # Расчёт обеих вертикальных границ служит только предварительным фильтром.
                    for bound in (0, 255):
                        product = multiply((y1 - y2) & 65535, (x1 - bound) & 65535, 0, 0)
                        n = (product['high'] << 16) | product['low']
                        n = n - (1 << 32) if n & (1 << 31) else n
                        d = (x2 - x1) & 65535
                        d = d - 65536 if d & 32768 else d
                        if not d:
                            continue
                        try:
                            quotient = divide(n, d, int(x2 < x1), 0, 0)[0]
                        except ValueError:
                            continue
                        translated = (quotient + y1) & 65535
                        if translated < 32768 and 120 <= (translated & 255) <= 127:
                            intersections.append(dict(bound=bound, translated_first=translated,
                                                      numerator=n, divisor=d))
                    if not intersections:
                        continue
                    counts['suspicious_intersections'] += 1
                    clip = Clipping(banks, get_registers({'SP': 0xBFFE}, None, False), ops, 24, 12)
                    clip.word(0xBFFE, 0x3FFF)
                    for address, value in ((0xCF0B, x1), (0xCF0D, y1), (0xCF1B, x2), (0xCF1D, y2)):
                        clip.word(address, value)
                    clip.byte(0xCF0F, c1)
                    clip.byte(0xCF1F, c2)
                    clip.single_edge()
                    accepted = bool(clip.r[1] & 64)
                    output = [clip.byte(0x9000 + n) for n in range(clip.byte(0x9BA3))]
                    if accepted:
                        counts['accepted_clipped_edges'] += 1
                    candidate = dict(base=[depth, first, second], edge=[i, j],
                        projected_points=[[x1, y1], [x2, y2]], codes=[c1, c2],
                        preliminary_intersections=intersections,
                        clipping_accepted=accepted, clipped_bytes=output)
                    if first_rejected is None:
                        first_rejected = candidate
                    if accepted and any(120 <= value <= 127 for value in output[1::2]):
                        return dict(candidate=candidate, counts=counts, first_filtered_candidate=first_rejected)
    return dict(candidate=None, counts=counts, first_filtered_candidate=first_rejected)


def main():
    from CheckActionClippedLineRefresh import check_original_st11_gate
    result = search()
    assert result['candidate'] is None
    assert result['counts'] == dict(prepared_bases=85470, admitted_bases=85212,
        suspicious_intersections=3840, accepted_clipped_edges=0)
    first = result['first_filtered_candidate']
    assert first['base'] == [721, 553, 31088] and first['edge'] == [13, 17]
    assert any(row['bound'] == 255 and row['translated_first'] == 382
               for row in first['preliminary_intersections'])
    # Подтверждение первого ложного кандидата непрерывным CPU-проходом полного исходного объекта.
    cpu = check_original_st11_gate(553, projection_base=first['base'])
    assert cpu['cases'] == 12 and cpu['all_36_skipped_bytes_untouched']
    assert cpu['all_projected_vertices_accepted'] and cpu['original_primitive_renderer_executed']
    result.update(passed=True, original_disk_sha256=cpu['original_disk_sha256'],
        CPU_full_model_control=cpu, original_model_vertices_and_primitives_preserved=True,
        search_depths=[721, 722, 736, 768, 800, 896, 1024, 1536],
        search_preselection='vertical_intersection_low_byte_120_to_127_after_nonnegative_translation',
        only_original_line_edges_checked=True, numeric_clipping_not_CPU_search=True,
        projected_first_boundaries_and_second_wrap_boundaries_sampled=True,
        all_bases_or_orientations_exhausted=False, global_queue_byte_unusedness_proved=False,
        full_CPU_register_and_RAM_contract_proved=False, native_execution=False, assembly_executed=False)
    (ROOT / 'Tools/Disasm/Reports/St11QueueAliasSearchVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, counts=result['counts'], CPU_profiles=cpu['cases'])))


if __name__ == '__main__':
    main()
