"""Значение QuadrantCode на пути от DrawMapScene до диспетчера дуги.

Документация: ../../../Docs/ArcWorkspace.md#какой-код-получает-дуга-из-drawmapscene
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from InspectMapArcStackDomain import BRANCH, walk
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from InspectZ80 import ROOT, decoder


REPORTS = ROOT / 'Tools/Disasm/Reports'
BYTE = 0xDFAD


def inspect_prefix(code):
    """Каждый путь до продолжения маркеров либо обходит дугу, либо заменяет весь байт."""
    pending = [(0xC000, False)]
    states, exits, skips = set(), set(), set()
    while pending:
        pc, written = state = pending.pop()
        if state in states:
            continue
        states.add(state)
        if pc == 0xC0A4:
            exits.add(written)
            continue
        assert 0xC000 <= pc <= 0xC0A1
        raw = bytes.fromhex(code[pc]['hex'])
        following = pc + len(raw)
        op = code[pc]['operation']
        if pc == 0xC0A1:
            assert written and op == 'CALL #DFC3'
        elif branch := BRANCH.fullmatch(op):
            assert branch[1] in ('JR', 'JP') and branch[2]
            target = int(branch[3], 16)
            assert pc < target <= 0xC0A4 and not 0xC093 < target < 0xC0A4
            if target == 0xC0A4:
                assert not written and branch[2] == 'NC'
                skips.add(pc)
            pending.append((target, written))
        elif pc == 0xC09E:
            assert not written and op == 'LD (#DFAD),A'
            written = True
        else:
            assert not op.startswith(('JP ', 'CALL ', 'RET', 'RST', 'PUSH ', 'POP '))
            assert '(' not in op or '(#' in op
            if operand := absolute_operand(raw):
                _, first, width = operand
                assert BYTE not in range(first, first+width)
        pending.append((following, written))
    assert exits == {False, True} and skips == {0xC058, 0xC091}
    return len(states)


def indirect_reads(code, visited, writes, modified):
    """Разделяем все чтения (HL) между растром и страницами таблиц."""
    ops = {pc: code[pc]['operation'] for pc in visited}
    # Команды с неявным доступом к памяти здесь ограничены проверенным стеком.
    assert {op.split()[0] for op in ops.values()} <= set(
        'LD JR CALL ADD EXX JP SUB INC RET AND POP PUSH BIT XOR EX SBC OR DEC CP NEG CPL RRC RLC SRL DJNZ RRA'.split())
    refs = {pc for pc, op in ops.items() if '(' in op and '(#' not in op}
    assert len(refs) == 40 and all('(HL)' in ops[pc] for pc in refs)
    assert not refs.intersection(modified)
    assert writes == {pc for pc in refs if ops[pc] == 'LD (HL),A'}
    xor_reads = {pc for pc in refs if ops[pc] == 'XOR (HL)'}
    assert {pc+1 for pc in xor_reads} == writes

    # От чтения хвоста до XOR адрес остаётся в той же паре HL даже при замене JR C на JR NC.
    tails = {}
    for start in (0xE41B, 0xE430, 0xE446, 0xE458):
        assert ops[start] == 'LD A,(HL)'
        pending, seen, ends = [start+1], set(), set()
        while pending:
            pc = pending.pop()
            if pc in seen:
                continue
            seen.add(pc)
            if pc in xor_reads:
                ends.add(pc)
                continue
            op = ops[pc]
            if branch := BRANCH.fullmatch(op):
                assert branch[1] == 'JR'
                pending.append(int(branch[3], 16))
                if not branch[2]:
                    continue
            else:
                assert op in ('LD B,#00', 'AND A', 'LD B,A', 'LD A,#FF', 'SRL B', 'ADD A,A',
                              'CPL', 'LD A,B', 'DEC B')
            pending.append(pc+len(bytes.fromhex(code[pc]['hex'])))
        assert ends
        tails[start] = sorted(ends)
    assert tails == {0xE41B: [0xE42C, 0xE440], 0xE430: [0xE440], 0xE446: [0xE455], 0xE458: [0xE468]}

    # До каждого чтения страница задана через LD H,n и INC H, младший байт не ограничиваем.
    targets = {int(b[3], 16) for op in ops.values() if (b := BRANCH.fullmatch(op))}
    pages = {}
    for start, end in ((0xE516, 0xE51E), (0xE536, 0xE53E), (0xE5E8, 0xE5ED),
                       (0xE626, 0xE62B), (0xE65E, 0xE664)):
        assert not targets.intersection(range(start+1, end))
        assert not modified.intersection(range(start, end))
        assert ops[start] in ('LD H,#EE', 'LD H,#E9')
        high, pc = int(ops[start][-2:], 16), start+2
        while pc < end:
            op = ops[pc]
            if op == 'INC H':
                high += 1
            elif pc in refs:
                assert op in ('LD B,(HL)', 'LD A,(HL)', 'ADD A,(HL)', 'LD E,(HL)', 'LD D,(HL)')
                pages[pc] = high
            else:
                assert op in ('LD L,C', 'LD L,A')
            pc += len(bytes.fromhex(code[pc]['hex']))
        assert pc == end
    assert Counter(pages.values()) == {0xEE: 4, 0xEF: 4, 0xF0: 2, 0xE9: 1, 0xEA: 1}
    assert BYTE >> 8 not in pages.values()
    assert refs - writes == xor_reads | tails.keys() | pages.keys()
    return dict(bitmap_XOR=sorted(xor_reads), closing_reads_to_XOR=tails, table_read_high_byte=pages,
                count=len(refs - writes))


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry, = (r for r in manifest['entries'] if r['slot'] == 7)
    data = disk[entry['offset']:entry['offset'] + entry['length']]
    assert data[0x1FAD] == 0x0F and data[0x93:0xA4].hex() == '0867afcb033f17cb043f1732addfcdc3df'
    flow = (REPORTS / 'ControlFlow.json').read_bytes()
    code = {r['address']: r for g in json.loads(flow) if g['name'] == 'Map' for r in g['instructions']}
    image = bytearray(65536)
    image[0xC000:0xC000+len(data)] = data
    decode = decoder(image)
    stores, direct = [], {}
    for pc, row in sorted(code.items()):
        assert row['slot'] == 7 and row['offset'] == pc - 0xC000
        item, = decode.disassemble(pc, pc+1, 'h')
        raw = bytes.fromhex(row['hex'])
        assert raw == item.bytes and item.operation == row['operation']
        if kind := memory_store_kind(raw):
            stores.append(dict(PC=pc, operation=row['operation'], kind=kind))
        if operand := absolute_operand(raw):
            mode, address, width = operand
            if BYTE in range(address, address+width):
                direct[pc] = (mode, width)
    assert len(code) == 4636 and len(stores) == 762
    assert Counter(direct.values()) == {('write', 1): 1, ('read', 1): 7, ('read', 2): 6}
    assert direct.pop(0xC09E) == ('write', 1)
    prefix_states = inspect_prefix(code)
    # Прежние расчёты адресов применяем только к тем же инструкциям и условиям.
    hashes = {}
    def read(name, source):
        content = (REPORTS / (name + '.json')).read_bytes()
        hashes[name] = sha256(content).hexdigest()
        report = json.loads(content)
        assert report['passed'] and report['original_disk_sha256'] == manifest['sha256']
        assert sha256(Path(__file__).with_name(source).read_bytes()).hexdigest() == report['producer_sha256']
        return report

    layout = read('MapLayoutWriteDomainsInspection', 'InspectMapLayoutWriteDomains.py')
    assert layout['control_flow_sha256'] == sha256(flow).hexdigest() and layout['store_sites'] == stores
    assert layout['functions_sha256'] == sha256((REPORTS / 'Functions.json').read_bytes()).hexdigest()
    covered = {0xCA3E}
    lo, hi = layout['offset_loop_destination_interval']
    assert not lo <= BYTE <= hi
    for group in layout['table_destination_domains']:
        lo, hi = group['destination_interval']
        assert not lo <= BYTE <= hi
        for site in group['sites']:
            assert site['PC'] not in covered
            covered.add(site['PC'])
    assert covered == {s['PC'] for s in stores if s['kind'] in ('indirect_data', 'block_data')}
    assert len(covered) == 162

    # Обход с настоящими возвратами и восстановлением RasterStack. Адрес внешнего возврата не является командой KARTA.
    visited = set()
    class Commands(dict):
        def __getitem__(self, pc):
            visited.add(pc)
            return super().__getitem__(pc)
    dispatcher = walk(Commands(code), 0xDFC3)
    prefix = walk(code, 0xC000, 0xC0A4)
    assert len(visited) == 1027 and dispatcher['states'] == 10590
    assert set(direct) <= visited and 0xC09E not in visited
    assert prefix['stack_write_offset_interval'] == [-16, -1] and prefix['return_SP_offsets'] == [0]
    first = read('FirstMapStackCertificateInspection', 'InspectFirstMapStackCertificate.py')
    sp = first['observed_entry']['SP']
    assert sp == 0x5FF7 and first['observed_entry']['PC'] == 0xC000
    assert set(range(sp-16, sp)) <= set(first['own_Map_stack_writes']) and BYTE not in range(sp-16, sp+2)
    counts = Counter(s['kind'] for s in stores if s['PC'] in visited)
    assert counts == {'implicit_stack': 105, 'absolute_data': 25, 'indirect_data': 12}
    raster, = (r for r in layout['table_destination_domains'] if r['function'] == 'RasterizeArcEdges')
    assert raster['destination_interval'] == [0x4000, 0x57FF]
    assert {s['PC'] for s in raster['sites']} == covered.intersection(visited)
    # Доступные прямые входы, включая внутренние помощники. При нормальных кодах точек таблица отсечения не входит в дугу.
    calls = set()
    for pc, row in code.items():
        if branch := BRANCH.fullmatch(row['operation']):
            target = int(branch[3], 16)
            if target in visited and pc not in visited:
                calls.add((pc, target))
            assert not 0xC093 < target < 0xC0A4
    assert calls == {(0xC0A1, 0xDFC3)}
    zones = (0, 1, 2, 4, 5, 6, 8, 9, 10)
    pairs = [(a, b) for a in zones for b in zones]
    indices = {16*a+b if a else 16*b+a for a, b in pairs}
    assert len(pairs) == 81 and len(indices) == 73
    roots = {image[0xDE00+i] + 256*image[0xDF00+i] for i in indices}
    assert 0xAD not in indices and roots.isdisjoint(visited | set(range(0xC093, 0xC0A4)))
    # Переключаемые JR меняют только условие. Оба исхода уже включены в обход.
    patches = (REPORTS / 'ModifiedCode.json').read_bytes()
    changed = [r for r in json.loads(patches) if r.get('target_region') == 'Map'
               and (r['target_instruction'] in visited or 0xC000 <= r['target_instruction'] < 0xC0A4)]
    assert len(changed) == 33
    opcodes = set()
    for patch in changed:
        pc = patch['target_instruction']
        assert patch['size'] == 1
        if pc == patch['target']:
            assert code[pc]['operation'].startswith('JR C,')
            opcodes.add(pc)
        else:
            assert patch['target'] == pc+1 and code[pc]['operation'].startswith(('LD A,#', 'LD C,#', 'CP #', 'OR #', 'ADD A,#', 'SUB #'))
    assert opcodes == {0xE426, 0xE438, 0xE44F, 0xE460}
    assert image[0xDFC5:0xDFCC].hex() == '1f3e3838023e30'
    indirect = indirect_reads(code, visited, covered.intersection(visited), {r['target_instruction'] for r in changed})
    writer = (REPORTS / 'ArcQuadrantWriterDomainVerification.json').read_bytes()
    domain = json.loads(writer)
    assert domain['passed'] and domain['original_disk_sha256'] == manifest['sha256']
    assert domain['start'] == 0xC093 and domain['stop'] == 0xDFC3
    assert domain['quadrant_value_counts'] == [16384]*4 and domain['upper_bits_always_zero_after_original_writer']
    hashes['ArcQuadrantWriterDomainVerification'] = sha256(writer).hexdigest()
    return dict(passed=True, original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow).hexdigest(),
                producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                modified_code_sha256=sha256(patches).hexdigest(), evidence_sha256=hashes,
                instructions=len(code), store_classes=Counter(s['kind'] for s in stores),
                prefix_states=prefix_states, writer=0xC09E, direct_call=0xC0A1, original_value=image[BYTE],
                values_after_writer=[0, 1, 2, 3], direct_read_PCs=sorted(direct),
                dispatcher_instructions=len(visited), dispatcher_states=dispatcher['states'], dispatcher_stores=counts,
                call_prefix_states=prefix['states'], first_entry_SP=sp, first_prefix_stack_interval=[sp-16, sp-1],
                conditional_JR_sites=sorted(opcodes), indirect_and_block_domains_checked=len(covered),
                raster_contract=raster['assumptions'], clip_pairs=len(pairs), valid_clip_indices=len(indices),
                dispatcher_indirect_reads=indirect, rejection_PCs=[0xC058, 0xC091],
                both_rejection_paths_skip_writer_and_dispatch=True, prior_value_used_by_direct_arc_reads=False,
                normal_bitmap_and_stack_required=True, other_contexts_exhausted=False,
                CPU_execution=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS / 'MapArcQuadrantFlowInspection.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены пути DrawMapScene к 13 чтениям QuadrantCode, в диспетчере 1027 адресов инструкций')
