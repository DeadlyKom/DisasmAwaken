"""Жизненный цикл двух физических экземпляров FClipCornerState в KARTA и D3D.

Документация: ../../../Docs/ClipCases.md#накопление-углов-карты-и-сброс-в-предпросмотре
"""
from collections import Counter
from hashlib import sha256
from itertools import permutations, product
import json
from pathlib import Path

from skoolkit import CSimulator
from skoolkit.simutils import SP

from InspectPreviewMaskIndexFlow import inputs as preview_domains
from InspectSeenFlagResults import inspect as flag_effects
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectZ80 import ROOT

REPORTS = ROOT/'Tools/Disasm/Reports'


def geometry(slot, disk):
    """Загружаем одну страницу и выполняем её собственные установщики окна 128 на 96."""
    h = disk[16*slot:16*(slot+1)]
    start = (h[15]*16+h[14])*256
    size = int.from_bytes(h[11:13], 'little')
    assert size <= 16384
    m = bytearray(65536)
    m[0xC000:0xC000+size] = disk[start:start+size]
    m[0x7FFE:0x8000] = bytes([255, 63])
    cpu = CSimulator(m, dict(SP=0x7FFE, HL=0x5F7F, DE=0))
    for pc in ([0xE011] if slot == 6 else [0xC49B, 0xD0C3]):
        cpu.registers[SP] = 0x7FFE
        cpu.registers[6], cpu.registers[7] = 95, 127
        cpu.run(pc, 0x3FFF)
        assert cpu.registers[SP] == 0x8000
    return cpu


def code_of(x, y):
    side = (2 if x < 0 else 1 if x >= 128 else 0) | (8 if y < 0 else 4 if y >= 96 else 0)
    return (15-side)*16+side


def draw(cpu, slot, points, seen=None):
    """В первом вызове берём дисковую отметку, во втором оставляем результат предыдущего вызова."""
    m, r = cpu.memory, cpu.registers
    r[SP] = 0x7FFE
    address = 0xC24F if slot == 6 else 0xDE39
    if seen is not None:
        m[address] = seen
    if slot == 6:
        # Предпросмотр замыкает список и сам обнуляет отметки до первого ребра.
        m[0x8CF0:0x8CF0+len(points)] = bytes(i*5 for i in range(len(points)))
        r[6], r[7], r[2] = 0x8C, 0xF0, len(points)
        for k, (x, y) in enumerate(points):
            m[0xC600+5*k:0xC605+5*k] = ((x & 65535).to_bytes(2, 'little')
                                         + (y & 65535).to_bytes(2, 'little') + bytes([code_of(x, y)]))
        cpu.run(0xE171, 0x3FFF)
    else:
        # На карте классификатор вычисляет коды точек из мировых координат при начале окна #4000, #4000.
        m[0x6300:0x6304] = bytes([0, 0, 64, 64])
        r[6], r[7], r[4], r[5] = 0x99, 0x3D, 0x99, 0x70
        for k, (x, y) in enumerate(points):
            x, y = x+16384, y+16384
            m[0x993D+5*k:0x9942+5*k] = bytes([x >> 8, y >> 8, x & 255, y & 255, 0])
        m[0x9970:0x9971+len(points)] = bytes([0x20 | len(points)]+[5*i for i in range(len(points))])
        cpu.run(0xD1AC, 0x3FFF)
    assert r[SP] == 0x8000
    return m[address]


def exercise(slot, disk):
    pts = list(product((-40, 64, 167), (-30, 48, 125)))
    assert len({code_of(*point) for point in pts}) == 9
    cpu = geometry(slot, disk)
    base, regs = bytes(cpu.memory), cpu.registers[:]
    addr = 0xC24F if slot == 6 else 0xDE39
    assert base[addr] == 0

    def reset():
        cpu.memory[:] = base
        cpu.registers[:] = regs

    # Поиск коротких примеров для всех масок без подстановки результата или начальных отметок.
    witnesses, trials = {}, {}
    for count in (3, 4, 5):
        buckets = Counter()
        for vertices in permutations(pts, count):
            reset()
            value = draw(cpu, slot, vertices)
            buckets[value] += 1
            witnesses.setdefault(value, vertices)
        assert all(0 <= v < 16 for v in buckets)
        trials[count] = dict(sorted(buckets.items()))
    assert sorted(witnesses) == list(range(16))
    assert [len(t) for t in trials.values()] == ([15, 16, 16] if slot == 6 else [11, 15, 16])
    # Проверка каждого прежнего значения на всех найденных примерах.
    states = 0
    for value, points in witnesses.items():
        reset()
        assert draw(cpu, slot, points) == value
        expected, expected_regs = bytes(cpu.memory), cpu.registers[:]
        for old in range(256):
            reset()
            result = draw(cpu, slot, points, old)
            assert result == (value if slot == 6 else value | old), (slot, value, old, result)
            if slot == 6:
                assert bytes(cpu.memory) == expected and cpu.registers == expected_regs
            else:
                assert bytes(cpu.memory[0x4000:0x5B00]) == expected[0x4000:0x5B00]
            states += 1
    # Вторая фигура наследует память и регистры первой, меняем только аргументы очередного вызова.
    for a, p in witnesses.items():
        for b, q in witnesses.items():
            reset()
            assert draw(cpu, slot, p) == a
            assert draw(cpu, slot, q) == (b if slot == 6 else a | b)
    return dict(slot=slot, grid=pts, counts_by_vertex_count_and_mask=trials,
                representatives=witnesses, old_byte_trials=states, successive_pairs=256,
                full_memory_and_register_comparison=slot == 6, screen_comparison=True)


def inspect():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    checksum = sha256(disk).hexdigest()
    hashes = {}

    def load(name):
        raw = (REPORTS/(name+'.json')).read_bytes()
        hashes[name] = sha256(raw).hexdigest()
        result = json.loads(raw)
        if name.endswith('Inspection'):
            assert result['passed'] and result['original_disk_sha256'] == checksum
            if 'producer_sha256' in result:
                producer = Path(__file__).with_name('Inspect'+name[:-10]+'.py')
                assert sha256(producer.read_bytes()).hexdigest() == result['producer_sha256']
        return result

    # Повторно сверяем исходные команды и зависимости адресных ограничений.
    preview, evidence = preview_domains()
    flow = load('ControlFlow')
    results = flag_effects()
    assert json.loads(json.dumps(results)) == load('SeenFlagResultsInspection')
    effects = {l['slot']: l for l in results['layouts']}
    map_code = {i['address']: i for g in flow if g['name'] == 'Map' for i in g['instructions']}
    mapping = load('MapWorkspaceReadsInspection')
    for name, digest in mapping['inputs_sha256'].items():
        assert sha256((REPORTS/(name+'.json')).read_bytes()).hexdigest() == digest
    assert mapping['read_positions'] == 787
    domains = load('PreviewFlagReadDomainsInspection')
    stack = load('PreviewFlagStackDomainsInspection')
    for name, digest in stack['dependency_report_sha256'].items():
        assert sha256((REPORTS/name).read_bytes()).hexdigest() == digest
    writers = load('PreviewFlagWriteDomainsInspection')
    map_stack = load('MapSeenFlagsStackDomainInspection')
    for name, digest in map_stack['dependencies_sha256'].items():
        assert sha256((REPORTS/(name+'.json')).read_bytes()).hexdigest() == digest
    map_writes = load('MapSeenFlagsWriteDomainInspection')
    assert not map_writes['absolute_overlaps'] and map_writes['initial_SeenFlags'] == 0
    assert map_stack['targets'] == [0xDE39, 0xDF39]
    assert map_stack['union_of_profile_offsets'] == [-24, -1]
    assert map_stack['all_390_positions_have_some_conditional_profile']
    summary = []
    for slot, addr, code in ((6, 0xC24F, preview), (7, 0xDE39, map_code)):
        h = disk[16*slot:16*(slot+1)]
        start = (h[15]*16+h[14])*256
        assert disk[start+addr-0xC000] == 0
        absolute, stack_pcs, indirect = {}, set(), set()
        for pc, row in code.items():
            raw = bytes.fromhex(row['hex'])
            assert row['slot'] == slot and row['offset'] == pc-0xC000
            assert disk[start+row['offset']:start+row['offset']+len(raw)] == raw
            if access := absolute_operand(raw):
                kind, at, width = access
                if at <= addr < at+width:
                    absolute[pc] = kind, width
            kind = memory_store_kind(raw)
            if kind in ('stack_exchange', 'implicit_stack'):
                stack_pcs.add(pc)
            if kind in ('indirect_data', 'block_data'):
                indirect.add(pc)
        # Каждая позиция чтения ограничена хотя бы одной доказанной областью без SeenFlags
        # либо относится к одному из двадцати BIT и двадцати SET по самому полю.
        if slot == 6:
            assert absolute == {0xE178: ('write', 1)}
            assert [code[pc]['operation'] for pc in (0xE171, 0xE172, 0xE175, 0xE178)] == [
                'XOR A', 'LD (#C250),A', 'LD (#C22B),A', 'LD (#C24F),A']
            rows = domains['excluded'] + domains['remaining']
            assert len(rows) == 383
            reads = set()
            for row in rows:
                bounds = row.get('conditional_exclusions', row.get('known_domains'))
                assert bounds
                if all(addr in d.get('exact_addresses', range(d['low'], d['high']+1)) for d in bounds):
                    reads.add(row['PC'])
            sets = set()
            assert {r['pc'] for r in writers['conditional_indirect_domains']} == indirect
            for r in writers['conditional_indirect_domains']:
                lo, hi = r['domain_inclusive']
                if lo <= addr <= hi:
                    assert lo == hi == addr
                    sets.add(r['pc'])
            assert len(stack_pcs) == 340
            assert stack_pcs == {p for item in stack['contexts'] for p in item['writer_PCs']}
            assert all(not a <= addr <= b for item in stack['contexts'] for a, b in item['domains'])
        else:
            assert not absolute and len(stack_pcs) == map_stack['stack_store_positions'] == 390
            reads = set(mapping['indirect_SeenFlags_reads'])
            sets = {r['PC'] for r in map_writes['conditional_SET_writers'] if r['target'] == addr}
            assert len(indirect) == 162
            assert sets | {r['PC'] for r in map_writes['other_indirect_block_sites_excluded']} == indirect
        bits = set(effects[slot]['sites'])
        assert len(bits) == len(sets) == 20 and bits.isdisjoint(sets) and bits | sets == reads
        for group, op in ((bits, 'BIT'), (sets, 'SET')):
            assert Counter(code[pc]['operation'] for pc in group) == {f'{op} {i},(HL)': 5 for i in range(4)}
        # Начальное значение нулевое, ни одна установка угла не создаёт старших разрядов.
        reachable = {0}
        for bit in range(4):
            reachable |= {v | 1 << bit for v in reachable}
        assert reachable == set(range(16))
        summary.append(dict(slot=slot, address=addr, bit_sites=sorted(bits), set_sites=sorted(sets),
                            direct_reset=sorted(absolute), indirect_stores=len(indirect),
                            stack_stores=len(stack_pcs), conditional_value_domain=sorted(reachable)))
    return dict(passed=True, original_disk_sha256=checksum, inputs_sha256=hashes,
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                preview_proof_inputs=evidence['inputs_sha256'], addresses=summary,
                experiments=[exercise(slot, disk) for slot in (6, 7)],
                valid_codes_tables_and_stack_domains_required=True, arbitrary_internal_entries=False,
                IRQ_execution=False, external_aliases_exhausted=False, full_UI=False, CPU_execution=True,
                assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS/'CornerFlagLifetimeInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('Для KARTA и D3D проверены 16 масок, 4096 прежних значений на модуль и 256 пар вызовов')
