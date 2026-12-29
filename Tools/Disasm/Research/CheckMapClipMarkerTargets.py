"""границы прямого перехода #D4DC в изображения маркеров банка KARTA.

документация ../../../Docs/ArcWorkspace.md#переход-из-созданной-точки-карты
"""
from hashlib import sha256
from inspect import getsource
import json
from pathlib import Path

from InspectInterfaceFlagAccessors import memory_store_kind
from InspectRenderHeaderAbsoluteAccesses import absolute_operand


ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
MARKERS = range(0xCDC3, 0xD0C3)
VALID = tuple(((15-u) << 4) | u for u in (0, 1, 2, 4, 5, 6, 8, 9, 10))


def dispatched(first, second):
    # нулевой код и общая внешняя сторона пропускают ребро, внутренняя пара рисуется напрямую
    mask = first | second
    if not first or not second or mask & 0xF0 != 0xF0 or mask & 15 == 0:
        return None
    if first == 0xF0:
        first, second = second, first
    return (~first & 0xF0) | (second & 15)


def indices(left, right):
    return {j for a in left for b in right if (j := dispatched(a, b)) is not None}


def target_domain(image, low_indices, high_indices):
    # расширяем каждый допускающий запись байт до 0..255 независимо от остальных байтов
    result = {}
    for j in range(256):
        lows = range(256) if j in low_indices else (image[0x1E00+j],)
        highs = range(256) if j in high_indices else (image[0x1F00+j],)
        possible = {256*h+l for h in highs for l in lows if 256*h+l in MARKERS}
        if possible:
            result[j] = possible
    return result


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slot, = (s for s in manifest['entries'] if s['slot'] == 7)
    image = disk[slot['offset']:slot['offset']+slot['length']]
    assert image == (ROOT / (slot['path']+'.bin')).read_bytes()
    flow = (REPORTS / 'ControlFlow.json').read_bytes()
    functions = sha256((REPORTS / 'Functions.json').read_bytes()).hexdigest()
    hashes = {}

    def evidence(name):
        raw = (REPORTS / (name+'Inspection.json')).read_bytes()
        hashes[name] = sha256(raw).hexdigest()
        report = json.loads(raw)
        assert report['passed'] and report['original_disk_sha256'] == manifest['sha256']
        assert report['control_flow_sha256'] == sha256(flow).hexdigest()
        assert report['functions_sha256'] == functions
        script = Path(__file__).with_name('Inspect'+name+'.py')
        assert report['producer_sha256'] == sha256(script.read_bytes()).hexdigest()
        return report

    layout = evidence('MapLayoutWriteDomains')
    flags = evidence('MapSeenFlagsWriteDomain')
    stack = evidence('MapStackReadDomains')
    lower = evidence('MapLowerHelperWriteDomain')
    assert layout['store_classifier_sha256'] == sha256(getsource(memory_store_kind).encode()).hexdigest()
    assert flags['layout_report_sha256'] == hashes['MapLayoutWriteDomains']

    # проверка адресов исходных операций по слоту 7 и классификации каждого места записи
    group, = (g for g in json.loads(flow) if g['name'] == 'Map')
    code = {r['address']:r for r in group['instructions']}
    assert len(code) == len(group['instructions']) == 4636
    sites, direct = [], {}
    for pc, row in sorted(code.items()):
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 7 and row['offset'] == pc-0xC000
        assert image[row['offset']:row['offset']+len(raw)] == raw
        kind = memory_store_kind(raw)
        if kind:
            sites.append(dict(PC=pc, kind=kind, operation=row['operation']))
        if kind == 'absolute_data':
            mode, address, width = absolute_operand(raw)
            assert mode == 'write' and width in (1, 2)
            for a in range(address, address+width):
                if 0xDE00 <= a <= 0xDFFF:
                    direct.setdefault(a, []).append(pc)
    assert sites == layout['store_sites']
    assert sum(s['kind'] == 'absolute_data' for s in sites) == 210

    # проверка 162 косвенных и блочных мест, включая выделение точного адреса у SET
    setters = set()
    for src in flags['conditional_SET_writers']:
        pc = src['PC']
        assert src['target'] == 0xDE39 and src['prefix'][0]['hex'] == '2139de'
        assert all(code[i['address']]['hex'] == i['hex'] for i in src['prefix'])
        assert bytes.fromhex(code[pc]['hex']) == bytes([0xCB, 0xC6 + 8*src['bit']])
        setters.add(pc)
    assert len(setters) == 20
    lo, hi = layout['offset_loop_destination_interval']
    assert hi < 0xDE00 and lo <= hi
    covered = {0xCA3E}
    overlap = set()
    for table in layout['table_destination_domains']:
        lo, hi = table['destination_interval']
        table_sites = {s['PC'] for s in table['sites']}
        if lo <= 0xDFFF and hi >= 0xDE00:
            assert table['function'] == 'MapClipCases' and table_sites == setters
            overlap.update(table_sites)
        assert covered.isdisjoint(table_sites)
        covered.update(table_sites)
    assert overlap == setters and len(covered) == 162
    assert covered == {s['PC'] for s in sites if s['kind'] in ('indirect_data', 'block_data')}

    # ограничение на каждый профиль стека и запись помощников в фиксированную память
    stack_sites = set()
    for profile in stack['symbolic_profiles']:
        for item in profile['own_Map_stack_write_sites']:
            stack_sites.add(item['PC'])
            assert all(-24 <= offset <= -2 for offset in item['word_offsets'])
    assert len(stack_sites) == 390 and len(stack['symbolic_profiles']) == 43
    assert stack_sites == {s['PC'] for s in sites if s['kind'] == 'implicit_stack'}
    assert lower['pixel_data_interval'] == [0x4000, 0x57FF]
    assert all(a < 0xC000 for a in lower['nonpixel_data_addresses'])
    assert lower['glyph_30_kernel_bodies_and_7_nonpixel_bodies_are_below_C000']
    assert all(a < 0xC000 for helper in lower['lower_helpers']
               for op in helper['data_writes'] for a in op['destinations'])

    # сопоставление исходных проверок пары, обмена концов и вычисления индекса
    assert image[0x1255:0x1288] == bytes.fromhex(
        '3a0fde321fde47dd5e00dd5601ed530bdedd5e02dd5603ed530ddea7dd7e04320fde282aa72827b0472fe6f0202078e60f2020')
    assert image[0x12A8:0x12D1] == bytes.fromhex(
        '2a1bde222fde2a1dde2231de3a1fde3233de2a0bde2234de2a0dde2236de3a0fde3238dedde5cd8bd4')
    assert image[0x148B:0x14DD] == bytes.fromhex(
        '3e01323ade3a33defef02027473a38de3233de783238de2a2fdeed5b34de2234deed532fde2a31deed5b36de2236de'
        'ed5331deaf323bde3a33de2fe6f06f3a38dee60fb56f26de5e2456eb11ddd4d5d5d5e9')
    low = {a & 255 for a in direct if a < 0xDF00} | {0x39}
    high = {a & 255 for a in direct if a >= 0xDF00}
    assert max(low) == 0x7A and high == set(range(0xAB, 0xC3)) | {0xC4}
    assert low.isdisjoint(high) and all(image[0x1E00+j] == 0 for j in high)
    assert not any(0xCD <= b <= 0xD0 for b in image[0x1F00:0x2000])
    domains = target_domain(image, low, high)
    targets = {0xCE00, 0xCF00, 0xD000}
    assert domains == {j:targets for j in high}
    normal = indices(VALID, VALID)
    right = indices(VALID, range(256))
    left = indices(range(256), VALID)
    assert len(normal) == 40 and normal.isdisjoint(high)
    assert len(right) == 136 and right & high == {0xAB, 0xAC, 0xAD, 0xAE, 0xAF, 0xB0, 0xC0}
    assert len(left) == 64 and left & high == {0xB0, 0xB4, 0xC0, 0xC1, 0xC2}
    assert dispatched(0x5A, 0xAB) == 0xAB and dispatched(0x5A, 0xAC) == 0xAC

    # отрицательный контроль, допущение произвольной записи в младший байт рушит ограничение
    changed = target_domain(image, low | {0xAB}, high)
    assert changed[0xAB] == set(MARKERS) and len(changed[0xAB]) == 768

    # нижняя граница по результатам CPU, учитываем только первый переход каждого кадра
    observed = json.loads((REPORTS / 'MapPhase3GeneratedJumpVerification.json').read_bytes())
    assert observed['passed'] and observed['original_disk_sha256'] == manifest['sha256']
    assert observed['control_flow_sha256'] == sha256(flow).hexdigest() and observed['bank'] == 1
    pairs = observed['pairs']
    assert len(pairs) == 6 and all(p['control']['target'] == 0xD779 for p in pairs)
    witnesses = sorted((p['moved']['second_point_Y_high'], p['moved']['target']) for p in pairs)
    assert witnesses == sorted((j, t) for j in (0xAB, 0xAC) for t in targets)
    return dict(passed=True, original_disk_sha256=manifest['sha256'], bank=1, slot=7,
                control_flow_sha256=sha256(flow).hexdigest(), functions_sha256=functions,
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), evidence_sha256=hashes,
                original_KARTA_sha256=sha256(image).hexdigest(), dispatch=0xD4DC, indices_checked=256,
                direct_sites=210, indirect_and_block_sites=len(covered), stack_sites=len(stack_sites),
                absolute_writers=direct, setters=sorted(setters), possible_low_writes=sorted(low),
                possible_high_writes=sorted(high), original_high_CD_through_D0=0,
                valid_pair_indices=sorted(normal), arbitrary_second_indices=len(right),
                arbitrary_first_indices=len(left), arbitrary_second_high_overlap=sorted(right & high),
                arbitrary_first_high_overlap=sorted(left & high), conditional_marker_targets=sorted(targets),
                CPU_report_witnesses=witnesses, hypothetical_low_AB_writable_target_count=len(changed[0xAB]),
                bounded_stack_screen_and_helper_domains_required=True,
                outside_writes_interrupts_and_damaged_tables_excluded_by_assumption=True,
                effects_after_first_jump_excluded=True, normal_UI_reachability_proved=False,
                CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = check()
    (REPORTS / 'MapClipMarkerTargetsVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('Индексов', result['indices_checked'], 'цели', [hex(a) for a in result['conditional_marker_targets']])
