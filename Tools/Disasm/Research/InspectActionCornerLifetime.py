"""Состояние углов двух копий полётного отсекателя и записи через временный SP.

Документация: ../../../Docs/ClipDispatchPrefixData.md#сброс-и-накопление-в-двух-копиях
"""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import permutations, product
import json
from pathlib import Path
import re

from skoolkit import CSimulator
from skoolkit.simutils import SP

from CheckActionParameterActivation import flat_action
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectSeenFlagResults import inspect as shared_evidence
from InspectZ80 import ROOT

REPORTS = ROOT/'Tools/Disasm/Reports'
SEEN, BLOCK = 0xCF07, 0xCF03


def relative_writes(code, start, stops):
    """На обеих ветвях каждого условия вычисляем смещения байтов PUSH от переданного SP."""
    pending = [(start, 0)]
    visited, pushes, ends = set(), defaultdict(set), set()
    while pending:
        pc, offset = state = pending.pop()
        assert -12 <= offset <= 12
        if pc in stops:
            ends.add(pc)
            continue
        if state in visited:
            continue
        visited.add(state)
        row = code[pc]
        op = row['operation']
        raw = bytes.fromhex(row['hex'])
        if op.startswith('PUSH '):
            offset -= 2
            pushes[pc].update((offset, offset+1))
        elif op.startswith('POP '):
            offset += 2
        elif op in ('INC SP', 'DEC SP'):
            offset += 1 if op == 'INC SP' else -1
        elif branch := re.fullmatch(r'(?:JP|JR) (?:([A-Z]+),)?#([0-9A-F]{4})', op):
            pending.append((int(branch[2], 16), offset))
            if not branch[1]:
                continue
        else:
            assert not op.startswith(('RET', 'DJNZ', 'JP ', 'JR ')) and 'SP' not in op
            assert memory_store_kind(raw) not in ('implicit_stack', 'stack_exchange')
        pending.append((pc+len(raw), offset))
    assert ends == stops
    return pushes


def stack_bounds(flow, stack, prior):
    """Отделяем временные указатели от обычного стека в нижних 48 КБ адресного пространства."""
    action, ordinary = {}, defaultdict(set)
    for group in flow:
        phase = group['name']
        if phase not in ('ActionBoot', 'Action'):
            continue
        for row in group['instructions']:
            pc = row['address']
            if phase == 'Action':
                action[pc] = row
                if 0xC000 <= pc < 0xE020:
                    continue
            if memory_store_kind(bytes.fromhex(row['hex'])) == 'implicit_stack':
                ordinary[phase].add(pc)
    assert {p: len(v) for p, v in ordinary.items()} == {'ActionBoot': 37, 'Action': 578}
    op = {pc: row['operation'] for pc, row in action.items()}
    assert len(stack['stack_operations']) == 51
    for item in stack['stack_operations']:
        assert op[item['pc']] == item['operation']
    # При обычном возврате из умножения IX указывает на продолжение внутри вычислителя.
    # Выход через IY возвращает управление к восстановлению SP либо к обходу записей.
    callers = {pc for pc, ins in op.items() if ins == 'JP #AF43'}
    assert callers == {0x6AAA, 0x6C3D, 0x6CAE, 0x6DCE, 0xAD04, 0xE149}
    for pc in callers:
        assert op[pc-4] == f'LD IY,#{pc+3:04X}'
        assert op[pc+3] == ('JP PE,#E0E2' if pc == 0xE149 else 'LD SP,#0000')
    assert op[0xD192] == 'JP (IX)' and op[0xAFF3] == 'JP (IY)'
    for pc, ins in op.items():
        if 0xAF43 <= pc <= 0xAFF3 or 0xD12C <= pc <= 0xD192:
            assert not ins.startswith(('PUSH ', 'POP ', 'RET', 'CALL ', 'RST ', 'EX (SP)'))
    assert stack['line_stride_interval']['no_original_implicit_stack_operations_before_restore']
    assert op[0xE15B] == op[0xE48C] == op[0x7348] == op[0xE5AE] == 'LD SP,HL'
    assert [op[pc] for pc in (0xE0D1, 0xE0D4, 0xE157, 0xE15A)] == [
        'LD BC,#0040', 'LD HL,#A100', 'LD DE,#0020', 'ADD HL,DE']
    assert all(op[pc] == 'LD H,#8F' for pc in (0xE455, 0xE46D, 0xE47C))
    assert (op[0xE486], op[0xE48B]) == ('ADD A,#0E', 'LD L,A')
    assert [op[pc] for pc in (0xE5A8, 0xE5AA, 0xE5AB, 0xE5AD)] == [
        'LD A,IXL', 'LD L,A', 'LD A,IXH', 'LD H,A']
    # Сами участки чтения записей и извлечения узла не делают записей через SP.
    assert not relative_writes(action, 0xE4BA, {0xE4D5})
    assert not ordinary['Action'].intersection(range(0xE0E4, 0xE15C))
    assert not ordinary['Action'].intersection(range(0xE16A, 0xE1B2))
    assert not ordinary['Action'].intersection(range(0xE4A3, 0xE4A6))
    bounds = {}
    # До восстановления исходный стек указывает на компоненту, проекцию или хвост узла очереди.
    for name, start, ends, bases, expected in (
        ('tractor', 0x7349, {0x73A3}, [0xA100+64*i for i in range(128)], (0, 5)),
        ('components', 0xE5AF, {0xE604, 0xE658}, [0xA100+64*i for i in range(26)], (0, 5)),
        ('view', 0xE15C, {0xE16A}, [0xA120+64*i for i in range(25)], (-6, -1)),
        ('queue', 0xE48D, {0xE4A3}, [0x8F00+((n+14) & 255) for n in range(256)], (-11, -1))):
        pushes = relative_writes(action, start, ends)
        shifts = set.union(*pushes.values())
        assert shifts == set(range(expected[0], expected[1]+1))
        addresses = {base+offset for base in bases for offset in shifts}
        assert {BLOCK, SEEN}.isdisjoint(addresses)
        assert set(pushes) <= ordinary['Action']
        ordinary['Action'].difference_update(pushes)
        bounds[name] = dict(pushes={pc: sorted(s) for pc, s in pushes.items()}, base_count=len(bases),
                            minimum=min(addresses), maximum=max(addresses))
    assert len(ordinary['Action']) == 563
    # Даже за пределом списка при всех 256 выровненных базах шесть байтов не затрагивают смещение 7.
    aliases = [(i, target) for i in range(256) for target in (BLOCK, SEEN)
               if 0 <= target-(0xA100+64*i) < 6]
    assert aliases == [(0xB8, BLOCK)]
    # При произвольном SP слово PUSH покрывает адрес a только при S=a+1 или S=a+2.
    danger = {s for s in range(65536) if {BLOCK, SEEN}.intersection(((s-1) & 65535, (s-2) & 65535))}
    assert danger == {0xCF04, 0xCF05, 0xCF08, 0xCF09}
    common = prior['shared_stores']['stack']
    assert len(common['work_PUSH_sites']) == 24 and common['ordinary_stack_sites'] == 233
    return dict(work_pushes=bounds, outside_shared_stack_positions=615, special_outer_pushes=15,
                ordinary_outer_sites={k: len(v) for k, v in ordinary.items()}, forbidden_SP_before_PUSH=sorted(danger),
                expanded_component_domain_aliases=aliases, shared_special_sites=24, shared_ordinary_sites=233,
                original_entries_markers_IX_bases_and_saved_SP_required=True, ordinary_stack_in_fixed_RAM_required=True,
                all_runtime_SP_values_proved=False)


def point(x, y):
    code = (2 if x < 0 else 1 if x > 255 else 0) | (8 if y < 0 else 4 if y > 95 else 0)
    return ((x & 65535).to_bytes(2, 'little') + (y & 65535).to_bytes(2, 'little')
            + bytes([((code ^ 15) << 4) | code]))


def execute(image):
    """Вход замкнутого многоугольника и вход одиночного отрезка на одном окне 256 на 96."""
    grid = list(product((-64, 127, 319), (-30, 47, 125)))
    assert len({point(*v)[4] for v in grid}) == 9
    source = bytearray(image)
    source[0xBFFE:0xC000] = bytes([255, 63])
    cpu = CSimulator(source, dict(SP=0xBFFE))
    m, r = cpu.memory, cpu.registers
    base, initial = bytes(m), r[:]
    assert base[SEEN] == base[BLOCK] == 0

    def reset():
        m[:] = base
        r[:] = initial

    def polygon(vertices):
        m[0xA000:0xA000+len(vertices)] = bytes(5*i for i in range(len(vertices)))
        for i, p in enumerate(vertices):
            m[0x8E00+i*5:0x8E05+i*5] = point(*p)
        r[6], r[7], r[2], r[SP] = 0xA0, 0, len(vertices), 0xBFFE
        cpu.run(0xC000, 0x3FFF)
        assert r[SP] == 0xC000 and m[BLOCK] == 0
        return m[SEEN]

    def segment(p, q):
        m[0xCF0B:0xCF10], m[0xCF1B:0xCF20] = point(*p), point(*q)
        r[SP] = 0xBFFE
        cpu.run(0xC941, 0x3FFF)
        assert r[SP] == 0xC000 and m[BLOCK] == 1
        return m[SEEN]

    # Получаем маски из исходного нуля на всех размещениях разных вершин из девяти областей окна.
    examples, counts = {}, {}
    for size in (3, 4, 5):
        masks = Counter()
        for vertices in permutations(grid, size):
            reset()
            value = polygon(vertices)
            examples.setdefault(value, vertices)
            masks[value] += 1
        counts[size] = dict(sorted(masks.items()))
    assert sorted(examples) == list(range(16))
    assert [len(m) for m in counts.values()] == [15, 16, 16]
    # При входе с любого прежнего байта сброс должен удалить все отличия до возврата.
    for value, vertices in examples.items():
        reset()
        assert polygon(vertices) == value
        regs, expected = r[:], bytes(m)
        for old in range(256):
            reset()
            m[SEEN] = old
            assert polygon(vertices) == value and r == regs and bytes(m) == expected
    # У отрезка сброса нет. Проверяем сохранение прежних битов и независимость выходных пар.
    trace = Counter()
    for p, q in product(grid, repeat=2):
        reset()
        mask = segment(p, q)
        assert 0 <= mask < 16
        trace[mask] += 1
        size, page = m[0x9BA3], bytes(m[0x9000:0x9100])
        for old in range(256):
            reset()
            m[SEEN] = old
            assert segment(p, q) == old | mask
            assert m[0x9BA3] == size and bytes(m[0x9000:0x9100]) == page
        # Проверка всех масок, оставленных настоящим полигоном, без подстановки SeenFlags.
        for previous, vertices in examples.items():
            reset()
            assert polygon(vertices) == previous
            assert segment(p, q) == previous | mask
    return dict(mask_counts_by_vertex_count=counts, examples=examples, polygon_old_byte_cases=4096,
                segment_mask_counts=dict(sorted(trace.items())), segment_old_byte_cases=20736,
                consecutive_polygon_segment_cases=1296, polygon_full_memory_and_registers_compared=True,
                segment_output_size_and_page_compared=True)


def inspect():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    hashes = {}

    def read(name):
        data = (REPORTS/(name+'.json')).read_bytes()
        hashes[name] = sha256(data).hexdigest()
        return json.loads(data)

    flow, stack = read('ControlFlow'), read('ActionStackOriginsInspection')
    modified = read('ModifiedCode')
    prior = read('SeenFlagResultsInspection')
    assert prior == json.loads(json.dumps(shared_evidence()))
    assert stack['passed'] and stack['original_disk_sha256'] == manifest['sha256']
    assert stack['modified_code_sha256'] == hashes['ModifiedCode'] and modified
    assert stack['control_flow_sha256'] == prior['control_flow_sha256'] == hashes['ControlFlow']
    proof = stack_bounds(flow, stack, prior)
    # Физические копии сверяются до замены верхнего окна в модели.
    physical = {}
    for slot in (17, 19):
        item, = (x for x in manifest['entries'] if x['slot'] == slot)
        physical[slot] = disk[item['offset']:item['offset']+item['length']]
    assert physical[17][0x6000:0x8020] == physical[19] and len(physical[19]) == 0x2020
    images = {}
    for slot in (17, 19):
        ram = bytearray(flat_action())
        assert ram[0xC000:] == physical[17][0x6000:]
        if slot == 19:
            ram[0xC000:0xE020] = physical[19]
        images[slot] = execute(ram)
    assert images[17] == images[19]
    return dict(passed=True, original_disk_sha256=manifest['sha256'], inputs_sha256=hashes,
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                helper_sha256={n: sha256(Path(__file__).with_name(n+'.py').read_bytes()).hexdigest()
                               for n in ('CheckActionParameterActivation', 'InspectSeenFlagResults',
                                         'InspectInterfaceFlagAccessors')},
                stack=proof, results_per_copy=images[17], identical_results_for_slots=[17, 19],
                loader_or_native_reachability_proved=False, model_uses_prepared_geometry=True,
                original_index_and_address_contracts_required=True, external_aliases_exhausted=False,
                CPU_execution=True, IRQ_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS/'ActionCornerLifetimeInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('ACTION и 3DPART, 615 позиций стека, 16 масок, по 1296 пар вызовов для каждой копии')
