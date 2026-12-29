"""Записи в SeenFlags и след старших разрядов в регистре F при отсечении.

Документация: ../../../Docs/ClipDispatchPrefixData.md#побочные-разряды-регистра-f
"""
from collections import Counter
from graphlib import TopologicalSorter
from hashlib import sha256
from pathlib import Path
import json
import re

from InspectZ80 import ROOT, decoder
from InspectActionStackOrigins import polygon_scratch_domain
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from skoolkit import simulator, simtables
from skoolkit.simutils import A, F, H, L, PC, SP

REPORTS = ROOT / 'Tools/Disasm/Reports'
ZONES = (0, 1, 2, 4, 5, 6, 8, 9, 10)
# Слот, имя фазы, начало загрузки, отметки, страница целей, тело Case, продолжения ребра и многоугольника.
LAYOUTS = (
    (17, 'Action', 0x6000, 0xCF07, 0xCF00, 0xC07A, 0xC993, 0xC071),
    (19, 'ThreeD', 0xC000, 0xCF07, 0xCF00, 0xC07A, 0xC993, 0xC071),
    (7, 'Map', 0xC000, 0xDE39, 0xDE00, 0xD4E5, 0xD4DD, None),
    (6, 'D3D', 0xC000, 0xC24F, 0xCC00, 0xE1EB, 0xEB08, 0xE1E2),
)
# Эти табличные цели ведут сразу к записи второй точки, выходу или пересечению.
# Они не входят в общий участок из 1021 байта с проверками углов.
DIRECT_HELPERS = {
    0xCF00: ((0xC6D3, 0xC6EA), (0xC4F3, 0xC53D, 0xC588, 0xC5E4)),
    0xCC00: ((0xE846, 0xE85D), (0xE664, 0xE6AF, 0xE6FA, 0xE757)),
    0xDE00: ((0xDB42, 0xDB59), ()),
}
BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(Z|NZ|M|P|NC),)?#([0-9A-F]{4})')


def case_contexts(instruction, first, roots, tail, seen):
    """Стеки до BIT. Внешние помощники Case до проверки считаются вернувшимися."""
    end = first + 1021
    pending = [(root, (tail,)) for root in roots]
    visited, contexts = set(), set()
    while pending:
        pc, stack = state = pending.pop()
        if state in visited or not first <= pc < end:
            continue
        visited.add(state)
        assert 1 <= len(stack) <= 2
        op, following = instruction(pc)
        if op == 'RET':
            pending.append((stack[-1], stack[:-1]))
        elif branch := BRANCH.fullmatch(op):
            kind, condition, target = branch.groups()
            address = int(target, 16)
            assert kind in ('JP', 'CALL')
            if condition:
                pending.append((following, stack))
            if first <= address < end:
                pending.append((address, stack + (following,) if kind == 'CALL' else stack))
            elif kind == 'CALL':
                pending.append((following, stack))
            else:
                pending.append((stack[-1], stack[:-1]))
        else:
            if re.fullmatch(r'BIT [0-3],\(HL\)', op):
                assert instruction(pc - 3) == (f'LD HL,#{seen:04X}', pc)
                contexts.add((pc, stack))
            else:
                assert op == f'LD HL,#{seen:04X}' or re.fullmatch(r'SET [0-3],\(HL\)', op)
            pending.append((following, stack))
    return contexts


def follow_flags(instruction, contexts):
    """Обе ветви каждого условия до полной замены F3/F5 в основном и альтернативном наборах."""
    graph, erased, swapped = {}, set(), set()
    pending = [(instruction(pc)[1], stack, True, False) for pc, stack in contexts]
    while pending:
        pc, stack, main, other = state = pending.pop()
        if state in graph:
            continue
        graph[state] = []
        assert len(stack) <= 4

        def step(target, frames):
            successor = (target, frames, main, other)
            graph[state].append(successor)
            pending.append(successor)

        op, following = instruction(pc)
        if branch := BRANCH.fullmatch(op):
            kind, condition, target = branch.groups()
            # Ни одно из условий Z, NZ, M, P, NC и DJNZ не смотрит на F3 или F5.
            if condition or kind == 'DJNZ':
                step(following, stack)
            frames = stack + (following,) if kind == 'CALL' else stack
            step(int(target, 16), frames)
            continue
        if op == 'RET':
            assert stack, (pc, op)
            step(stack[-1], stack[:-1])
            continue
        if op == "EX AF,AF'":
            swapped.add(pc)
            main, other = other, main
        elif op.startswith('LD ') or op in ('INC HL', 'EX DE,HL', 'POP BC', 'POP DE', 'POP HL', 'PUSH HL', 'PUSH BC'):
            pass
        elif re.fullmatch(r'SET [0-3],\(HL\)', op):
            pass
        elif op in ('OR A', 'AND A', 'INC L', 'CPL', 'RLA', 'CP #04', 'CP #06',
                    'SBC HL,DE', 'ADC HL,HL', 'ADD HL,DE', 'SBC HL,BC', 'INC IXL', 'BIT 7,H'):
            # Читаемые Carry и старшие знаковые признаки от проверяемых разрядов не зависят.
            main = False
        elif re.fullmatch(r'BIT [0-3],\(HL\)', op):
            # Новое чтение порождает собственную зависимость, исследуемую от этого BIT отдельно.
            assert any(source == pc for source, _ in contexts)
            main = False
        else:
            raise AssertionError((hex(pc), op, main, other))
        if main or other:
            step(following, stack)
        else:
            erased.add(pc)
    # Топологический обход от выходов исключает цикл с сохранённой зависимостью.
    lengths = {}
    for state in TopologicalSorter(graph).static_order():
        lengths[state] = 1 + max((lengths[child] for child in graph[state]), default=0)
    return dict(states=len(graph), longest_path_after_BIT=max(lengths.values()),
                exchanges=sorted(swapped), replacements={f'{pc:04X}': instruction(pc)[0] for pc in sorted(erased)})


def check_bit_effects(memory, instruction, sites, seen):
    """Точный F при обоих входных Carry в используемой модели SkoolKit."""
    assert memory[seen] == 0 and len(sites) == 20
    cpu = simulator.Simulator(memory)
    r = cpu.registers
    cases = 0
    for pc in sorted(sites):
        op, following = instruction(pc)
        bit = int(op[4])
        set_first = instruction(following)[0].startswith('SET')
        branch_pc = following + 2 if set_first else following
        destination = int(instruction(branch_pc)[0].split('#')[1], 16)
        for carry in (0, 1):
            for value in range(256):
                memory[seen] = value
                r[F], r[PC], r[H], r[L] = 0xFE | carry, pc - 3, 0, 0
                cpu.run()
                assert r[PC] == pc and r[H] * 256 + r[L] == seen
                cpu.run()
                expected = 0x10 | carry | (value & 0x28) | (0 if value & (1 << bit) else 0x44)
                assert r[PC] == following and r[F] == expected
                assert memory[seen] == value
                # Проверка запомненного признака, SET не заменяет F, обе формы NZ читают прежний бит.
                if set_first:
                    cpu.run()
                r[SP] = 0x5FFE
                cpu.run()
                requested = bool(value & (1 << bit))
                assert r[PC] == (destination if requested else branch_pc + 3)
                assert r[SP] == 0x5FFE - 2 * (requested and set_first)
                if not set_first and not requested:
                    cpu.run()
                assert memory[seen] == value | (1 << bit) and r[F] == expected
                cases += 1
    memory[seen] = 0
    return cases


def check_replacements(memory, paths, seen):
    """На каждой границе сравнить все четыре сочетания F3 и F5 при одинаковых остальных входах."""
    cpu = simulator.Simulator(memory)
    initial = cpu.registers[:]
    sites = {int(pc, 16): op for path in paths for pc, op in path['replacements'].items()}
    cases = 0
    for pc, op in sorted(sites.items()):
        for operand in range(256):
            for base in (0, 1, 0xD6, 0xD7):
                for mask in (0, 8, 32, 40):
                    r = cpu.registers
                    r[:] = initial
                    r[A], r[F], r[PC] = operand, base | mask, pc
                    if op.startswith('BIT '):
                        r[H], r[L] = divmod(seen, 256)
                        memory[seen] = operand
                    elif op == 'INC L':
                        r[L] = operand
                    cpu.run()
                    if mask == 0:
                        expected = r[:]
                    else:
                        assert r == expected, (pc, op, operand, base, mask)
                    cases += 1
    memory[seen] = 0
    return dict(distinct_sites=len(sites), executions=cases, masks=[0, 8, 32, 40],
                other_flags=[0, 1, 0xD6, 0xD7])


def inspect_one(layout, data, flow):
    slot, phase, origin, seen, table, first, segment, polygon = layout
    memory = bytearray(65536)
    memory[origin:origin + len(data)] = data
    decode = decoder(memory)
    code = {row['address']: row for group in flow if group['name'] == phase for row in group['instructions']}
    checked = {}

    def instruction(pc):
        if pc not in checked:
            row = code[pc]
            assert row['slot'] == slot and row['offset'] == pc - origin
            item, = decode.disassemble(pc, pc + 1, 'h')
            assert item.bytes == bytes.fromhex(row['hex']) and item.operation == row['operation']
            checked[pc] = item.operation, pc + len(item.bytes)
        return checked[pc]

    # В каждый блок входят через LD HL с адресом отметок. Чужие прямые переходы после него исключены.
    blocks = {pc for pc in range(first, first + 1021)
              if pc in code and instruction(pc)[0] == f'LD HL,#{seen:04X}'}
    sites = {pc + 3 for pc in blocks}
    assert len(sites) == 20
    middle = set()
    for pc in sites:
        op, following = instruction(pc)
        assert re.fullmatch(r'BIT [0-3],\(HL\)', op)
        branch_first = instruction(following)[0].startswith('JP NZ,')
        set_pc, branch_pc = (pc + 5, pc + 2) if branch_first else (pc + 2, pc + 4)
        assert instruction(set_pc)[0] == 'SET' + op[3:]
        assert instruction(branch_pc)[0].startswith('JP NZ,' if branch_first else 'CALL NZ,')
        middle.update(range(pc, pc + 7))
    for row in code.values():
        match = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:[A-Z]+,)?#([0-9A-F]{4})', row['operation'])
        if match:
            assert int(match[1], 16) not in middle
    results = []
    for tail in (segment, polygon):
        if tail is None:
            continue
        indices = {16 * a + b for a in ZONES for b in ZONES if tail == polygon or a or not b}
        assert len(indices) == (81 if tail == polygon else 73)
        roots = {memory[table + i] | (memory[table + 256 + i] << 8) for i in indices}
        helpers, cuts = DIRECT_HELPERS[table]
        external = {pc for pc in roots if not first <= pc < first + 1021}
        assert external == set(helpers + (cuts if tail == polygon else ()))
        assert roots.isdisjoint(middle)
        for pc in external:
            instruction(pc)
        # Проверяем продолжение от JP (HL) и число подставленных адресов возврата.
        pushes = 1 if tail == polygon else 3
        prefix = tail - 4 - pushes
        assert instruction(prefix)[0] == f'LD DE,#{tail:04X}'
        assert all(instruction(pc)[0] == 'PUSH DE' for pc in range(prefix + 3, tail - 1))
        assert instruction(tail - 1)[0] == 'JP (HL)'
        contexts = case_contexts(instruction, first, roots, tail, seen)
        assert {pc for pc, _ in contexts} == sites and len(contexts) == 28
        traversal = follow_flags(instruction, contexts)
        results.append(dict(tail=tail, indices=len(indices), unique_roots=len(roots), direct_helpers=sorted(external),
                            BIT_contexts=len(contexts), **traversal))
    cases = check_bit_effects(memory, instruction, sites, seen)
    replacements = check_replacements(memory, results, seen)
    return dict(slot=slot, phase=phase, replacement_controls=replacements, seen_address=seen, original_sha256=sha256(data).hexdigest(),
                sites=sorted(sites), instructions_checked=len(checked), model_BIT_cases=cases, paths=results)


def check_stack_stores(code, modified, stack):
    """Пределы записей с рабочим SP при штатных входах. CPU-стек задан вызывающим."""
    op = {pc: row['operation'] for pc, row in code.items()}
    assert {pc for pc, name in op.items() if name.startswith(('LD SP,', 'INC SP', 'DEC SP'))} == {
        0xD10E, 0xD128, 0xD263, 0xD5C3, 0xD698, 0xD79C, 0xDB9C, 0xDBA5, 0xDBB0, 0xDBBA,
        0xDE00, 0xDEEC, 0xDFD3, 0xDFD9, 0xDFDF, 0xDFE3}
    # Пять последовательностей возвращают SP из записанного двухбайтового операнда.
    for save, restore in ((0xD10A, 0xD128), (0xD5AA, 0xD263), (0xD694, 0xD79C),
                          (0xDDFC, 0xDEEC), (0xDFCF, 0xDFE3)):
        assert op[save] == f'LD (#{restore+1:04X}),SP' and op[restore] == 'LD SP,#0000'
    assert op[0xDE00] == 'LD SP,#0020' and not stack.intersection(range(0xDE00, 0xDEEC))
    assert not stack.intersection(range(0xDFD3, 0xDFE3))
    assert op[0xDFF2] == 'EX (SP),HL'
    # Цикл очистки заканчивается ровно у начала линейного буфера.
    clear = set(range(0xD116, 0xD126))
    assert op[0xD10E] == 'LD SP,#8C00' and op[0xD111] == 'LD HL,#FFFF'
    assert op[0xD114] == 'LD B,#60' and op[0xD126] == 'DJNZ #D116'
    assert all(op[pc] == 'PUSH HL' for pc in clear)
    pixels = range(0x8C00 - 2 * len(clear) * 0x60, 0x8C00)
    assert pixels.start == 0x8000
    # Рабочая пара заливки определяется обходом обеих ветвей от CheckRow.
    assert op[0xD5C3] == 'LD SP,#FFE0' and op[0xD5C6] == 'JP #D229'
    polygon = polygon_scratch_domain(code, modified)
    assert min(polygon['span_targets']) == 0xD1C2
    # В группе проекции восемь маскируемых входов либо одна или две особые точки.
    assert op[0xD698] == 'LD SP,#8E00'
    for phase in ('Action', 'ThreeD'):
        patches = {(r['writer'], r['target'], r['size']) for r in modified
                   if r.get('target_region') == phase and r['target_instruction'] == 0xD698}
        assert patches == {(0xD5D5, 0xD699, 1), (0xD799, 0xD699, 1)}
    assert (op[0xD709], op[0xD70B], op[0xD70D], op[0xD70F]) == (
        'CP #01', 'JR Z,#D727', 'CP #81', 'JR NZ,#D72F')
    assert (op[0xD713], op[0xD716], op[0xD729], op[0xD72C]) == (
        'LD HL,#D719', 'JP #D7A0', 'LD HL,#D794', 'JP #D7A0')
    jumps = [pc for pc in sorted(op) if 0xD72F <= pc < 0xD794 and op[pc] == 'JP NZ,#D7A0']
    assert len(jumps) == 8
    for pc in jumps:
        assert op[pc-3] == f'LD HL,#{pc+3:04X}'
    for pc in (0xDB9C, 0xDBA5, 0xDBB0, 0xDBBA):
        assert [op[pc + d] for d in (-4, -1, 0, 1, 2)] == [
            'LD HL,#0009', 'ADD HL,SP', 'LD SP,HL', 'EXX', 'JP (HL)']
    project = stack.intersection(range(0xD698, 0xDBBD))
    assert project == {0xD9AA, 0xDB97, 0xDBA0, 0xDBA8, 0xDBAB, 0xDBB5}
    assert all(op[pc] in ('PUSH DE', 'PUSH HL') for pc in project)
    # По договору ProjectRenderVertex два PUSH и прибавка девяти дают шаг пять.
    vertices = {0x8E00 + n + 5*j - k for n in range(256) for j in range(len(jumps)) for k in range(1, 5)}
    assert vertices == set(range(0x8DFC, 0x8F22))
    assert {0xCF03, 0xCF07}.isdisjoint(vertices.union(pixels, polygon['implicit_stack_write_addresses']))
    working = clear | project | set(polygon['PUSH_sites'])
    assert working <= stack and len(stack - working) == 233
    return dict(clear_range_inclusive=[pixels.start, pixels.stop - 1],
                polygon_scratch=polygon, projection_range_inclusive=[min(vertices), max(vertices)],
                work_PUSH_sites=sorted(working), ordinary_stack_sites=len(stack - working),
                separate_caller_stack_required=True, projection_two_push_contract_required=True)


def check_shared_stores(disk, entries, flow, results):
    """Общий код #C000..#E01F. Проверяем оба физических экземпляра относительно исходного TRD."""
    original = (REPORTS / 'ReuseByteIndexedWritersInspection.json').read_bytes()
    previous = json.loads(original)
    assert previous['passed'] and previous['original_disk_sha256'] == sha256(disk).hexdigest()
    for name, digest in previous['input_report_sha256'].items():
        assert sha256((REPORTS / name).read_bytes()).hexdigest() == digest
    research = ROOT / 'Tools/Disasm/Research'
    for path, field in ((research / 'InspectReuseByteWriters.py', 'source_script_sha256'),
                        (research / 'InspectRenderHeaderAbsoluteAccesses.py', 'absolute_decoder_source_sha256'),
                        (REPORTS / 'ActionPointerStoresInspection.json', 'ordinary_pointer_source_report_sha256')):
        assert sha256(path.read_bytes()).hexdigest() == previous[field]
    modified = json.loads((REPORTS / 'ModifiedCode.json').read_bytes())
    sources = [r for r in json.loads((REPORTS / 'SourceMap.json').read_bytes()) if r['slot'] == 19]
    copies = []
    for slot, phase, base, *_ in LAYOUTS[:2]:
        code = {r['address']: r for group in flow if group['name'] == phase for r in group['instructions']
                if 0xC000 <= r['address'] < 0xE020}
        assert len(code) == 4319
        memory = bytearray(65536)
        start = entries[slot]['offset'] + 0xC000 - base
        memory[0xC000:0xE020] = disk[start:start+0x2020]
        decode = decoder(memory)
        for pc, row in code.items():
            assert row['slot'] == slot and row['offset'] == pc - base
            item, = decode.disassemble(pc, pc + 1, 'h')
            assert item.bytes == bytes.fromhex(row['hex']) and item.operation == row['operation']
        copies.append({pc: row['hex'] for pc, row in code.items()})
    assert copies[0] == copies[1] and memory[0xCF07] == memory[0xCF03] == 0
    stores = {pc: kind for pc, raw in copies[1].items() if (kind := memory_store_kind(bytes.fromhex(raw)))}
    kinds = Counter(stores.values())
    assert kinds == {'implicit_stack': 256, 'absolute_data': 211, 'indirect_data': 93, 'stack_exchange': 1}
    assert not any(r.get('target_region') in ('Action', 'ThreeD') and r['target_instruction'] in stores
                   for r in modified)
    # В адресных операндах учитываем и второй байт слова, включая переход через #FFFF.
    hits = {0xCF03: [], 0xCF07: []}
    for pc, kind in sorted(stores.items()):
        if kind == 'absolute_data':
            mode, address, width = absolute_operand(bytes.fromhex(copies[1][pc]))
            assert mode == 'write'
            for dst in hits:
                if (dst - address) & 0xFFFF < width:
                    assert width == 1
                    hits[dst].append(pc)
    assert hits == {0xCF03: [0xC001, 0xC943], 0xCF07: [0xC007]}
    assert memory[0xC000:0xC00A].hex() == 'af3203cf32a39b3207cf'
    assert memory[0xC941:0xC946].hex() == '3e013203cf'
    # Повторно пересекаем сами множества адресов с обоими полями, без использования старых ответов.
    peers = [r for r in previous['remaining_three_phases_store_sites'] if r['region'] == 'ThreeD']
    assert len(peers) == len({r['PC'] for r in peers}) == kinds['indirect_data']
    masks, other, extra = {}, Counter(), []
    for row in peers:
        pc = row['PC']
        assert stores[pc] == 'indirect_data' and row['slot'] == 19
        assert row['file_offset'] == code[pc]['offset'] and row['original_hex'] == code[pc]['hex']
        assert row['operation'] == code[pc]['operation']
        assert any(r['path'] == row['source'] and r['offset'] <= row['file_offset'] < r['offset'] + r['length']
                   for r in sources)
        domain = row.get('conditional_destination_domain')
        if not domain:
            extra.append(pc)
        elif 'address' in domain:
            bit = domain['bit_set']
            assert domain['address'] == 0xCF07 and row['operation'] == f'SET {bit},(HL)'
            masks[pc] = bit
        else:
            if 'addresses' in domain:
                addresses = domain['addresses']
                assert all(0x9000 <= address < 0x9100 for address in addresses)
                group = 'explicit_90xx'
            else:
                addresses = range(*domain['range_end_exclusive'])
                group = f'{addresses.start:04X}..{addresses.stop-1:04X}'
            assert addresses and set(hits).isdisjoint(addresses)
            other[group] += 1
    assert other == {'8000..96FF': 33, '8000..9FFF': 8, '8E00..8EFF': 5, '9000..90FF': 22, 'explicit_90xx': 4}
    assert extra == [0xD1C0] and code[extra[0]]['operation'] == 'LD (BC),A'
    assert Counter(masks.values()) == {n: 5 for n in range(4)}
    for result in results[:2]:
        assert {pc + (5 if code[pc+2]['operation'].startswith('JP NZ,') else 2)
                for pc in result['sites']} == set(masks)
    stack = check_stack_stores(code, modified, {pc for pc, kind in stores.items()
                                               if kind in ('implicit_stack', 'stack_exchange')})
    # Замыкание от дискового нуля по сбросу и всем операциям выставления отдельной отметки.
    values = {0}
    while (next_values := values | {v | (1 << bit) for v in values for bit in masks.values()}) != values:
        values = next_values
    assert values == set(range(16))
    return dict(slots=[17, 19], instruction_count_per_copy=len(code), store_sites_per_copy=kinds,
                domains_report_sha256=sha256(original).hexdigest(), direct_writers=hits,
                SET_sites=masks, disjoint_indirect_under_original_contracts=other,
                separate_internal_entry_without_pointer_bound=extra, stack=stack,
                CornerBlock_domain=[0, 1], SeenFlags_upper_bound_set=sorted(values),
                all_combinations_observed=False, normal_entry_and_no_IRQ_required=True,
                unrelated_writers_and_other_phases_excluded=False)


def inspect_panel_banks(disk, entries):
    """Наблюдение одинаковых смещений банка 0 и банка 6 при загрузке с диска."""
    from CheckAwakenBasicRun import BasicLoadMemory
    from CheckBootBankFileReads import boot_memory, FileReadPorts
    from CheckControlsLegacySectorRead import run_with_rom
    from CheckScreenUpdate import put
    from CheckActionParameterActivation import flat_action
    from PackedResourceCodec import decode

    research = ROOT / 'Tools/Disasm/Research'
    basic = (research / 'vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (research / 'Runtime/Original/config/roms/trdos504t.rom').read_bytes()
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    start = entries[17]['offset']
    action = flat_action()
    assert bytes(action[0x8000:]) == disk[start+0x2000:start+0xA000]
    begin = entries[25]['offset']
    packed = disk[begin:begin+entries[25]['length']]
    screen = decode(packed)['data']
    assert len(screen) == 6912
    tracked = (0xCF03, 0xCF07)
    events = []
    class Memory(BasicLoadMemory):
        def __setitem__(self, address, value):
            if self.registers is not None and address in tracked:
                events.append((self.registers[PC], self.o7ffd & 7, address, value))
            super().__setitem__(address, value)
    memory = Memory()
    memory.roms = (basic, basic)
    memory.out7ffd(0x10)
    boot = boot_memory(basic, 17)
    put(memory, 0x4000, boot[0x4000:0x8000])
    put(memory, 0x8000, action[0x8000:0xC000])
    put(memory, 0xC000, action[0xC000:])
    bank0 = bytes(memory.banks[0])
    assert bank0 == disk[start+0x6000:start+0xA000]
    class Ports(FileReadPorts):
        def write_port(self, registers, port, value, offset=0):
            if port & 0x8002 == 0:
                memory.out7ffd(value)
            else:
                super().write_port(registers, port, value, offset)
    cpu = simulator.Simulator(memory, {'PC': 0x420C, 'SP': 0xBFFE, 'IY': 0x5C3A}, config={'fast_ldir': False})
    ports = Ports(0)
    cpu.set_tracer(ports)
    memory.registers = cpu.registers
    def set_rom(image):
        memory.memory[0] = image
    run_with_rom(cpu, basic, dos, set_rom, 0x422F)
    assert memory.o7ffd == 0x1E and bytes(memory[0xC000:0xC000+len(packed)]) == packed
    boundary = len(events)
    run_with_rom(cpu, basic, dos, set_rom, 0x4232)
    assert cpu.registers[SP] == 0xBFFE and memory.o7ffd == 0x1E
    assert bytes(memory.banks[0]) == bank0 and bytes(memory.banks[6][:6912]) == screen
    assert boundary == 0 and events == [(0xABC0, 6, a, 0xFF) for a in tracked]
    assert all(bank == 6 for _, bank, _, _ in events)
    return dict(packed_bytes=len(packed), reads=len(ports.attempts), TRDOS_writes=events[:boundary],
                unpack_writes=events[boundary:], addresses=tracked, panel_values=[screen[a-0xC000] for a in tracked],
                bank0_sha256_before_and_after=sha256(bank0).hexdigest(), bank6_SCREEN_matches_decoder=True,
                start=0x420C, stop=0x4232, original_DOS_executed=True, FDC_modelled=True, IRQ_delivered=False)


def check_outer_stores(disk, entries, flow):
    """Раздельные адресные условия загрузчика и полёта за пределами общей копии."""
    from InspectActionIndexedStoreInventory import destination
    from StationLegacyReturnPublication import inspect_delta

    history = inspect_delta()
    assert history['previous_full_registries_reconstructed_byte_identically']
    reports, hashes = {}, {}
    for suffix in ('ActionIndexedStoreInventory', 'ActionPointerStores', 'FlightBlockWrites'):
        raw = (REPORTS / (suffix + 'Inspection.json')).read_bytes()
        hashes[suffix] = sha256(raw).hexdigest()
        report = reports[suffix] = json.loads(raw)
        assert report['passed'] and report['original_disk_sha256'] == sha256(disk).hexdigest()
        script = ROOT / 'Tools/Disasm/Research' / ('Inspect' + suffix + '.py')
        assert sha256(script.read_bytes()).hexdigest() == report['source_script_sha256']
        version = 'previous_' if suffix == 'FlightBlockWrites' else ''
        assert report['control_flow_sha256'] == history[version + 'control_flow_sha256']
        if 'functions_sha256' in report:
            assert report['functions_sha256'] == history[version + 'functions_sha256']
    pointers, indices = reports['ActionPointerStores'], reports['ActionIndexedStoreInventory']
    assert pointers['source_map_sha256'] == history['source_map_sha256']
    assert pointers['indexed_store_report_sha256'] == hashes['ActionIndexedStoreInventory']
    raw_modified = (REPORTS / 'ModifiedCode.json').read_bytes()
    assert sha256(raw_modified).hexdigest() == indices['modified_code_sha256'] == pointers['modified_code_registry_sha256']
    targets = (0xCF03, 0xCF07)
    data_start = entries[17]['offset']
    stores, code = {}, {}
    for group in flow:
        phase = group['name']
        if phase not in ('Action', 'ActionBoot'):
            continue
        for row in group['instructions']:
            pc = row['address']
            if phase == 'Action' and 0xC000 <= pc < 0xE020:
                continue
            raw = bytes.fromhex(row['hex'])
            start = data_start + row['offset']
            assert row['slot'] == 17 and raw == disk[start:start+len(raw)]
            code[phase, pc] = row
            kind = memory_store_kind(raw)
            if kind is None:
                continue
            if kind == 'absolute_data':
                mode, addr, size = absolute_operand(raw)
                assert mode == 'write' and all(((a-addr) & 65535) >= size for a in targets)
            if destination(raw):
                assert kind == 'indirect_data'
                kind = 'indexed'
            stores[phase, pc] = kind
    counts = Counter(stores.values())
    assert len(code) == 7981 and counts == {
        'absolute_data': 558, 'indexed': 377, 'indirect_data': 58, 'block_data': 54, 'implicit_stack': 615}
    modified = [r for r in json.loads(raw_modified) if (r.get('target_region'), r.get('target_instruction')) in stores]
    assert {r['target_instruction'] for r in modified} == {0x612B, 0x792B, 0x7A67, 0xE8EE}
    assert all(stores[r['target_region'], r['target_instruction']] == 'indexed' and
               r['target'] == r['target_instruction'] + 3 and r['size'] == 1 for r in modified)
    # Отдельно различаем верхнее окно экрана и верхнее окно программы.
    aliases = []
    for kind, source, field in (('indirect_data', pointers, 'conditional_destination_domain'),
                                ('block_data', reports['FlightBlockWrites'], 'ordinary_entry_destination_certificate')):
        sites = {(s['region'], s['PC']): s for s in source['sites'] if (s['region'], s['PC']) in stores}
        assert set(sites) == {key for key, value in stores.items() if value == kind}
        for key, site in sites.items():
            assert site['original_hex'] == code[key]['hex'] and site['file_offset'] == code[key]['offset']
            domain = site[field]
            if 'addresses_modulo_64' in domain:
                assert domain['record_base_alignment'] == 64
                assert all(a % 64 not in domain['addresses_modulo_64'] for a in targets)
                continue
            if 'addresses' in domain:
                dest = domain['addresses']
            elif 'range_end_exclusive' in domain:
                dest = range(*domain['range_end_exclusive'])
            else:
                dest = range(*domain['virtual_range_end_exclusive'])
            overlap = set(targets).intersection(dest)
            if overlap:
                assert len(overlap) == 2
                aliases.append(key)
    assert set(aliases) == {('ActionBoot', 0x6015)} | {
        ('Action', pc) for pc in (0xAB3C, 0xABC0, 0xABD9, 0xAB5F, 0xABE0, 0xAC0B, 0xAC0D, 0xAC32)}
    assert [code['ActionBoot', pc]['operation'] for pc in (0x6003, 0x6006, 0x6008)] == [
        'LD BC,#7FFD', 'LD A,#17', 'OUT (C),A']
    # У индексных команд отдельно проверяем условие на базу. Само смещение её не устанавливает.
    assert indices['registered_mutable_displacement_site_count'] == 0
    assert code['ActionBoot', 0x4355]['operation'] == 'LD IX,#9300'
    assert code['Action', 0xE41E]['operation'] == 'LD IXH,#8F'
    assert [code['Action', pc]['operation'] for pc in (0xE6A7, 0xE6A9, 0xE6AB, 0xE6AD, 0xE6AF, 0xE6B1, 0xE6B3)] == [
        'LD L,#00', 'SRL A', 'RR L', 'SRL A', 'RR L', 'ADD A,#A1', 'LD H,A']
    indexed = {(s['region'], s['PC']): s for s in indices['sites']}
    assert set(indexed) == {key for key, value in stores.items() if value == 'indexed'}
    offsets = Counter()
    for key, site in indexed.items():
        assert site['hex'] == code[key]['hex'] and site['file_offset'] == code[key]['offset']
        reg, offset, _ = destination(bytes.fromhex(site['hex']))
        assert reg == site['register'] and offset == site['displacement']
        if key in (('ActionBoot', 0x4362), ('Action', 0xE469), ('Action', 0xE481)):
            assert reg == 'IX' and offset == 0
            continue
        offsets[offset] += 1
    assert sum(offsets.values()) == 374 and min(offsets) == 0 and max(offsets) == 38
    index_projection = {}
    for addr in targets:
        matches = [(i, n) for i in range(256) for n in offsets if 0xA100 + i*64 + n == addr]
        assert matches == [(0xB8, addr & 63)]
        index_projection[f'{addr:04X}'] = dict(offset=addr & 63, sites=offsets[addr & 63],
                                              numerical_index=0xB8, actual_index_observed=False)
    return dict(outer_instruction_count=len(code), store_sites=counts, input_sha256=hashes,
                numeric_overlap_before_bank_check=sorted(aliases), unlocked_boot_clear_bank=7,
                panel=inspect_panel_banks(disk, entries), indexed_record_formula=index_projection,
                record_base_and_index_provenance_required=True, other_resources_proved=False,
                stack_or_interrupt_writes_proved=False, no_other_memory_writers_proved=False)


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (REPORTS / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    results = []
    for layout in LAYOUTS:
        entry = entries[layout[0]]
        data = disk[entry['offset']:entry['offset'] + entry['length']]
        assert sha256(data).hexdigest() == entry['payload_sha256']
        results.append(inspect_one(layout, data, flow))
    # Две исходные записи имеют разные физические смещения, но равны на всём участке 3DPART.
    start = entries[17]['offset'] + 0x6000
    copy = entries[19]['offset']
    assert entries[19]['length'] == 0x2020 and disk[start:start+0x2020] == disk[copy:copy+0x2020]
    assert results[0]['paths'] == results[1]['paths']
    return dict(passed=True, original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
                shared_stores=check_shared_stores(disk, entries, flow, results),
                outer_stores=check_outer_stores(disk, entries, flow),
                model_sha256={module.__name__: sha256(Path(module.__file__).read_bytes()).hexdigest()
                              for module in (simulator, simtables)},
                total_BIT_cases=sum(row['model_BIT_cases'] for row in results), layouts=results,
                total_replacement_cases=sum(row['replacement_controls']['executions'] for row in results),
                isolated_flag_checks=True, normal_stack_required=True,
                normal_dispatch_with_original_code_required=True,
                other_memory_aliases_excluded=False, arbitrary_entry_points_covered=False,
                native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS / 'SeenFlagResultsInspection.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('Вызовов BIT', result['total_BIT_cases'], 'проверок замены F3/F5', result['total_replacement_cases'])
