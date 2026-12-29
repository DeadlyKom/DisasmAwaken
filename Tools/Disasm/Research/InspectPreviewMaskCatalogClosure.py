"""Доступность дополнительных пар D3D от каталога до заполнения строки.

Документация: ../../../Docs/PreviewEdgeMaskPages.md#выбор-масок-от-каталога-до-возврата
"""
from array import array
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack

from CheckPreviewFlagLifetime import original, setup, Simulator, CSimulator, SP, T
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectPreviewMaskIndexFlow import EXTRA, OFFSETS, inspect as mask_flow
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from InspectZ80 import ROOT

REPORTS = ROOT/'Tools/Disasm/Reports'
MODEL = range(0xF056, 0xF581)
POINTERS = range(0xD000, 0xD02C)
MASKS = range(0xC000, 0xC200)


def zoom_levels(seed, state):
    """Выбор расстояния настоящим AdjustPreviewThird, включая два отказа на границах."""
    third = 0xCDC4
    start = int.from_bytes(seed[third:third+2], 'little')
    assert start == 1500 and seed[0xCDC0:third] == bytes(4)
    cpu = Simulator(bytearray(seed))
    pending, seen = [start], {start}
    while pending:
        value = pending.pop()
        for delta in (-32, 32):
            cpu.memory[third:third+2] = value.to_bytes(2, 'little')
            cpu.registers[:] = state
            cpu.registers[6:8] = (delta & 65535).to_bytes(2, 'big')
            cpu.run(0xE0B5, 0x3FFF)
            actual = int.from_bytes(cpu.memory[third:third+2], 'little')
            expected = value+delta if 512 <= value+delta < 4096 else value
            assert actual == expected and cpu.registers[SP] == 0x8000
            if actual not in seen:
                seen.add(actual)
                pending.append(actual)
    assert seen == set(range(540, 4093, 32))
    return sorted(seen)


def headers(seed, state):
    """Начальное состояние и орбита переключателя при вызове в конце кадра."""
    cpu = Simulator(bytearray(seed))
    bodies = [bytes(seed[MODEL.start:MODEL.stop])]
    for _ in range(3):
        cpu.registers[:] = state
        cpu.run(0x6364, 0x3FFF)
        assert cpu.registers[SP] == 0x8000
        bodies.append(bytes(cpu.memory[MODEL.start:MODEL.stop]))
    assert bodies[1] == bodies[3] and len(set(bodies)) == 3
    return bodies[:3]


def streams(roots, body):
    """Разбирает физические потоки по счётчикам, без ограничения индексов масок при чтении."""
    records, ends = {}, []
    addresses = sorted(set(roots))
    for first, limit in zip(addresses, addresses[1:]+[MODEL.stop]):
        p = first-MODEL.start
        assert 1 <= body[p+1] <= 6
        p += 2
        count = 0
        while body[p]:
            count += body[p].bit_count()
            p += 4
        p += 1
        while body[p]:
            header = body[p]
            size = header & 15
            assert size >= (2 if header & 128 else 3)
            assert all(v % 5 == 0 and v//5 < count for v in body[p+1:p+1+size])
            records[p+MODEL.start] = header
            p += size+1
        assert p+MODEL.start+1 == limit
        ends.append(p+MODEL.start)
    assert len(ends) == 10 and len(records) == 223
    return records


def frame_series(seed, state, bodies, levels, index, roots):
    fast = CSimulator(list(seed), config={'fast_ldir': False, 'fast_djnz': False})
    ram, r = fast.memory, fast.registers
    first = array(r.typecode, state)
    flipped = bytearray(seed[MASKS.start:MASKS.stop])
    for addr in EXTRA:
        flipped[addr-MASKS.start] ^= 255
    assert sum(x!=y for x,y in zip(flipped, seed[MASKS.start:MASKS.stop])) == 192
    pairs = controls = 0
    times = []
    for step in (0, 1):
        for phase, body in enumerate(bodies):
            for z in levels:
                seed[MODEL.start:MODEL.stop] = body
                seed[0xCDC4:0xCDC6] = z.to_bytes(2, 'little')
                # Вход начинается с обновления углов. Первый POP выбирает указатель, второй заголовок.
                ram[:] = seed
                r[:] = first
                r[0] = step
                fast.run(0xE07F, 0xED42)
                assert int.from_bytes(ram[0xDA16:0xDA18], 'little') == z*127//128
                assert ram[0xCEFB] == 4*index+2 and r[SP] == roots[2*index+1]+2
                fast.run(0xED42, 0x3FFF)
                assert r[SP] == 0x8000 and ram[0xD000:0xD02C] == seed[0xD000:0xD02C]
                assert ram[MODEL.start:MODEL.stop] == bodies[1 if phase != 1 else 2]
                assert ram[0xC000:0xC200] == seed[0xC000:0xC200]
                expected, registers = bytes(ram), list(r)
                times.append(r[T])
                # Повтор от того же входа с инверсией ровно 192 байтов режимов 5..7.
                ram[:] = seed
                ram[0xC000:0xC200] = flipped
                r[:] = first
                r[0] = step
                fast.run(0xE07F, 0x3FFF)
                assert list(r) == registers and ram[0xC000:0xC200] == flipped
                ram[0xC000:0xC200] = seed[0xC000:0xC200]
                assert ram == expected, (index, step, phase, z)
                pairs += 1
                if z == 1500:
                    # Контроль чувствительности, изменение масок 0..4 должно отразиться на bitmap.
                    ram[:] = seed
                    for addr in MASKS:
                        if addr not in EXTRA:
                            ram[addr] ^= 255
                    r[:] = first
                    r[0] = step
                    fast.run(0xE07F, 0x3FFF)
                    assert ram[0x4000:0x5800] != expected[0x4000:0x5800], (index, step, phase)
                    controls += 1
    return dict(model_index=index, pointer=roots[2*index+1], pairs=pairs, bitmap_controls=controls,
                min_ticks=min(times), max_ticks=max(times))

def check_writers(load, mask, bodies, roots):
    code = {i['address']: i for group in load('ControlFlow') if group['name'] == 'D3D'
            for i in group['instructions']}
    # Охраняемые байты включают сами модели, а не только первые байты граней.
    fixed = set(MODEL) | set(POINTERS) | set(MASKS) | {0xCDC0, 0xCDC1, 0xCE00, 0xCE01}
    scope = fixed | {0xC23B}
    stack_sites = set()
    absolute_count = 0
    for pc, row in code.items():
        raw = bytes.fromhex(row['hex'])
        kind = memory_store_kind(raw)
        if kind in ('implicit_stack', 'stack_exchange'):
            stack_sites.add(pc)
        if kind == 'absolute_data':
            access, address, width = absolute_operand(raw)
            assert access == 'write' and fixed.isdisjoint((address+i)&65535 for i in range(width))
            if address <= 0xC23B < address+width:
                assert pc in (0xDC0E, 0xDD6A)
            absolute_count += 1
    assert absolute_count == 300
    writers = load('PreviewFlagWriteDomainsInspection')
    for row in writers['conditional_indirect_domains']:
        lo, hi = row['domain_inclusive']
        assert scope.isdisjoint(range(lo, hi+1))
    assert len(writers['conditional_indirect_domains']) == 97
    stack = load('PreviewFlagStackDomainsInspection')
    for filename, digest in stack['dependency_report_sha256'].items():
        assert sha256((REPORTS/filename).read_bytes()).hexdigest() == digest
    proven = set()
    for item in stack['contexts']:
        assert proven.isdisjoint(item['writer_PCs'])
        proven.update(item['writer_PCs'])
        for lo, hi in item['domains']:
            assert scope.isdisjoint(range(lo, hi+1))
    assert len(proven) == 340 and stack_sites == proven
    modes = load('PreviewFillModeDomainInspection')
    assert len(modes['external_station_call_scope']['direct_transfer_sites']) == 10
    toggled = {row['target'] for row in modes['direct_header_writers']}
    records = [streams(roots, body) for body in bodies]
    assert set(records[0]) == set(records[1]) == set(records[2])
    for start, end in ((0, 1), (1, 2), (2, 1)):
        changed = {MODEL.start+i for i, (u, v) in enumerate(zip(bodies[start], bodies[end])) if u != v}
        assert changed <= toggled and all(records[start][a] & 15 == records[end][a] & 15 for a in changed)
    assert len(toggled) == 13
    counts = [Counter(str(v >> 4) for v in rows.values() if v < 128) for rows in records]
    assert counts == modes['mode_counts_by_state']
    # Проверка частичного переключения. У двух групп разные опорные грани.
    seen = {pc: {v} for pc, v in records[0].items()}
    for change in modes['direct_header_writers']:
        source = 0xF0F0 if change['pc'] < 0x637E else 0xF2B7
        target = change['target']
        assert all(body[target-MODEL.start] == before[source-MODEL.start] ^ 0x60
                   for before, body in zip(bodies, (bodies[1], bodies[2], bodies[1])))
        seen[target].update(b[source-MODEL.start] ^ 0x60 for b in bodies)
    for pc, options in seen.items():
        assert {v & 0x8F for v in options} == {records[0][pc] & 0x8F}
    possible = {v >> 4 for options in seen.values() for v in options if v < 128}
    assert sorted(possible) == mask['incoming_modes'] == list(range(5))
    used = {0xC000 + 32*i + 2*n + k for n in possible for i in range(16) for k in OFFSETS.values()}
    assert set(MASKS)-used == EXTRA and len(EXTRA) == 192
    # Меняется только режим одной грани в рабочей копии, разбор обязан обнаружить 64 новых адреса.
    sample = next(pc for pc, v in records[0].items() if v < 128 and v >> 4 == 0)
    for n in (5, 6, 7):
        altered = bytearray(bodies[0])
        altered[sample-MODEL.start] |= n << 4
        test = streams(roots, altered)
        assert test.keys() == records[0].keys()
        indices = {header >> 4 for header in test.values() if header < 128}
        assert indices == possible | {n}
        extra = {0xC000 + 32*i + 2*j + k for i in range(16) for j in indices for k in OFFSETS.values()} - used
        assert len(extra) == 64 and extra <= EXTRA
    return dict(absolute_positions=absolute_count, indirect_positions=97, checked_stack_positions=len(proven),
                all_model_bytes=len(MODEL), pointers=len(roots), states=counts, positive_faces=219, polylines=4,
                preserved_stream_lengths=True, possible_modes=sorted(possible), regular_bytes=len(used),
                unreachable_as_catalog_masks=len(EXTRA), modified_header_controls=3, test_face=sample,
                bounds_require_intact_frames_and_registered_entries=True)


def inspect():
    disk, table = original()
    hashes = {}

    def load(name):
        raw = (REPORTS/(name+'.json')).read_bytes()
        data = json.loads(raw)
        hashes[name] = sha256(raw).hexdigest()
        if name != 'ControlFlow':
            assert data['passed'] and data['original_disk_sha256'] == disk
            if 'producer_sha256' in data:
                source = {'PreviewFillModeDomainInspection': 'PreviewModelPrimitiveStreams.py'}.get(
                    name, 'Inspect'+name.removesuffix('Inspection')+'.py')
                assert sha256(Path(__file__).with_name(source).read_bytes()).hexdigest() == data['producer_sha256']
        return data

    mask = load('PreviewMaskIndexFlowInspection')
    assert json.loads(json.dumps(mask_flow())) == mask
    selection = load('PreviewCatalogSelectionInspection')
    for name, digest in selection['dependency_sha256'].items():
        assert sha256((REPORTS/(name+'.json')).read_bytes()).hexdigest() == digest
    seed, state = setup(table, 0, 0, (128, 96, 0, 0))
    assert seed[0xC20C:0xC21E] == bytes.fromhex('FF7F000000000000FF7F000000000000FF7F')
    assert seed[0xCDC0:0xCDC4] == bytes(4) and seed[0xCE00:0xCE02] == bytes.fromhex('8080')
    levels = zoom_levels(seed, state)
    roots = unpack('<22H', seed[0xD000:0xD02C])
    assert roots[::2] == roots[1::2]
    assert sorted(set(roots)) == selection['pointers']['physical_model_addresses']
    assert selection['pointers']['table_offsets'] == list(range(0, 44, 2))
    bodies = headers(seed, state)
    proof = check_writers(load, mask, bodies, roots)
    assert hashes['ControlFlow'] == selection['control_flow_sha256']
    results = []
    for window in ((128, 96, 0, 0), (111, 71, 56, 64)):
        for selector, count in ((0, 7), (1, 4)):
            for model in range(count):
                current, registers = setup(table, selector, model, window)
                index = 7*selector + model
                assert current[0xCDC6] == 4*index
                assert current[0xCDC7:0xCDCA] == bytes(3)
                assert current[0xC20C:0xC21E] == seed[0xC20C:0xC21E]
                record = frame_series(current, registers, bodies, levels, index, roots)
                results.append(dict(window=window, **record))
    pairs = sum(r['pairs'] for r in results)
    controls = sum(r['bitmap_controls'] for r in results)
    assert pairs == 14784 and controls == 132
    report = dict(passed=True, original_disk_sha256=disk, input_sha256=hashes,
                  producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  setup_helper_sha256=sha256(Path(__file__).with_name('CheckPreviewFlagLifetime.py').read_bytes()).hexdigest(),
                  writer_profile=proof, zoom_values=len(levels), zoom_range=[levels[0], levels[-1]],
                  depth_range=[z*127//128 for z in (levels[0], levels[-1])], only_second_pointer_observed=True,
                  paired_frames=pairs, normal_mask_bitmap_controls=controls, results=results,
                  frame_input=0xE07F, unchanged_return_and_registers=True, copied_tables_unchanged=True,
                  assumptions=mask['assumptions'], prepared_seed_angles=[0, 0, 0],
                  header_states_and_angular_steps_varied_independently=True,
                  catalog_model_and_window_prepared=True, bank_4_D3D_only=True, outside_module_writers_excluded=False,
                  CPU_execution=True, IRQ_execution=False, assembly_executed=False, native_execution=False)
    (REPORTS/'PreviewMaskCatalogClosureInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('D3D, адреса масок при выборе из каталога, пар кадров', pairs, 'контрольных кадров', controls)


if __name__ == '__main__':
    inspect()
