"""Какие поля FPreviewEdgeMaskPhase могут читать штатные проходы D3D.

Документация: ../../../Docs/PreviewEdgeMaskPages.md#сохранение-индекса-маски-при-движении-рёбер
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

from InspectMapArcStackDomain import BRANCH
from InspectInterfaceFlagAccessors import memory_store_kind
from InspectPreviewEdgePointerDomains import mask_read_pages
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from InspectZ80 import ROOT, decoder


REPORTS = ROOT / 'Tools/Disasm/Reports'
EXTRA = {address for address in range(0xC000, 0xC200) if address % 16 >= 10}
# Смещение от 2*индекс в одной записи. +16 выбирает правый край, +1 выбирает второй байт.
OFFSETS = {0xD203: 16, 0xD205: 17, 0xD262: 0, 0xD264: 1, 0xD26C: 0, 0xD270: 16, 0xD274: 17}


def digest(data):
    return sha256(data).hexdigest()


def inputs():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    hashes = {}
    def load(name):
        raw = (REPORTS / (name+'.json')).read_bytes()
        hashes[name] = digest(raw)
        return json.loads(raw)

    flow = load('ControlFlow')
    load('Functions')
    modified = load('ModifiedCode')
    inventory = load('PreviewReadSitesInspection')
    domains = load('PreviewFlagReadDomainsInspection')
    modes = load('PreviewFillModeDomainInspection')
    writers = load('PreviewFlagWriteDomainsInspection')
    for report, source in ((inventory, 'InspectPreviewReadSites.py'), (domains, 'InspectPreviewFlagReadDomains.py'),
                           (writers, 'InspectPreviewFlagWriteDomains.py'), (modes, 'PreviewModelPrimitiveStreams.py')):
        assert report['passed'] and report['original_disk_sha256'] == digest(disk)
        assert report['producer_sha256'] == digest(Path(__file__).with_name(source).read_bytes())
    assert inventory['control_flow_sha256'] == modes['control_flow_sha256'] == hashes['ControlFlow']
    assert writers['control_flow_sha256'] == hashes['ControlFlow']
    assert inventory['functions_sha256'] == hashes['Functions']
    assert domains['inventory_sha256'] == hashes['PreviewReadSitesInspection']

    # Между двумя редакциями появились только две записи ActionBoot в операнды UpdateFrame.
    delta = {(0x434C, 0xAA9A), (0x4351, 0xA8BC)}
    additions = [p for p in modified if p['region'] == 'ActionBoot' and (p['writer'], p['target']) in delta]
    assert len(additions) == 2 and {(p['writer'], p['target']) for p in additions} == delta
    assert all((p['target_region'], p['target_slot'], p['target_bank'], p['size']) == ('Action', 17, 2, 1)
               for p in additions)
    earlier = [p for p in modified if p not in additions]
    legacy = digest((json.dumps(earlier, ensure_ascii=False, indent=2)+'\n').replace('\n', '\r\n').encode())
    assert legacy == inventory['modified_code_sha256']
    for group in (domains['dependency_report_sha256'], modes['reused_writer_proofs'],
                  writers['indirect_domain_source_report_sha256'],
                  modes['external_station_call_scope']['reused_evidence_sha256']):
        for path, expected in group.items():
            if path == 'Tools/Disasm/Reports/ModifiedCode.json':
                assert expected == legacy
            else:
                assert digest((ROOT / path).read_bytes()) == expected, path

    # Декодирование всех исходных команд D3D из физического файла слота 6.
    header = disk[96:112]
    start = (header[15]*16+header[14])*256
    memory = bytearray(65536)
    length = int.from_bytes(header[11:13], 'little')
    assert header[:3] == b'D3D' and length == 15978
    memory[0xC000:0xC000+length] = disk[start:start+length]
    decode = decoder(memory)
    rows = next(g['instructions'] for g in flow if g['name'] == 'D3D')
    code = {r['address']: r for r in rows}
    assert len(code) == len(rows) == 4086
    calls, index_access, stores = {}, {}, set()
    for pc, r in code.items():
        raw = bytes.fromhex(r['hex'])
        assert r['slot'] == 6 and r['offset'] == pc-0xC000 and r['offset']+len(raw) <= length
        item, = decode.disassemble(pc, pc+1, 'h')
        assert raw == item.bytes and r['operation'] == item.operation
        if operand := absolute_operand(raw):
            access, address, width = operand
            if address <= 0xC23B < address+width:
                index_access[pc] = (access, width)
            assert EXTRA.isdisjoint((address+i) & 65535 for i in range(width))
        if memory_store_kind(raw) in ('indirect_data', 'block_data'):
            stores.add(pc)
        if branch := BRANCH.fullmatch(item.operation):
            target = int(branch[3], 16)
            if not 0xD1C0 <= pc < 0xD518 and 0xD1C0 <= target < 0xD518:
                calls[pc] = item.operation
    assert calls == {0xDC31: 'CALL #D41B', 0xDC3A: 'CALL NC,#D41B', 0xDD88: 'CALL #D41B'}
    assert index_access == {0xD46A: ('read', 1), 0xDC0E: ('write', 1), 0xDD6A: ('write', 1)}
    assert len(stores) == 97 and stores == {r['pc'] for r in writers['conditional_indirect_domains']}
    for row in writers['conditional_indirect_domains']:
        lo, hi = row['domain_inclusive']
        assert row['operation'] == code[row['pc']]['operation'] and lo <= hi
        assert EXTRA.isdisjoint(range(lo, hi+1)) and not lo <= 0xC23B <= hi
    changes = [p for p in modified if p['target_slot'] == 6 and 0xD1C0 <= p['target'] < 0xD518]
    assert len(changes) == 28
    for p in changes:
        pc = p['target_instruction']
        assert p['target'] == pc+1 and code[pc]['operation'] in (
            'LD A,#00', 'LD HL,#0000', 'CP #00', 'ADD A,#00', 'SUB #00', 'XOR #00', 'OR #00', 'LD SP,#0000')
        assert p['size'] == len(bytes.fromhex(code[pc]['hex']))-1
    # Проверяем пересечение именно с 192 физическими позициями, а не с отдельной целью прежней проверки.
    sites = {z['PC']: z for z in inventory['sites']}
    records = domains['excluded'] + domains['remaining']
    assert len(sites) == len(records) == 383 and set(sites) == {r['PC'] for r in records}
    excluded, candidates = Counter(), set()
    for row in records:
        pc = row['PC']
        assert code[pc]['operation'] == row['operation'] == sites[pc]['operation']
        bounds = row.get('conditional_exclusions', row.get('known_domains'))
        assert any(0xC23B not in d.get('exact_addresses', range(d['low'], d['high']+1)) for d in bounds)
        if any(EXTRA.isdisjoint(d.get('exact_addresses', range(d['low'], d['high']+1))) for d in bounds):
            excluded[row['kind']] += 1
        else:
            candidates.add(pc)
    assert excluded == dict(indirect_data=224, CPU_stack=151, stack_exchange=1)
    pages = mask_read_pages(rows)
    assert set(pages['read_PCs']) == candidates == set(OFFSETS)
    assert pages['address_domain'] == [0xC000, 0xC1FF]
    assert modes['face_headers'] == 219 and modes['global_header_states'] == 3
    assert modes['mode_values_in_profile'] == list(range(5)) and modes['conditional_indirect_writer_sites'] == 97
    evidence = dict(original_disk_sha256=digest(disk), inputs_sha256=hashes, previous_modified_sha256=legacy,
                    changed_writers=sorted(delta), direct_fill_calls=sorted(calls), conditional_exclusions=excluded,
                    mode_accesses=index_access, indirect_store_sites=len(stores),
                    incoming_modes=modes['mode_values_in_profile'], assumptions=modes['assumptions'])
    return code, evidence


def check_slice(code, start, expected):
    for operation in expected:
        assert code[start]['operation'] == operation, (hex(start), operation)
        start += len(bytes.fromhex(code[start]['hex']))
    return start


def initial(code):
    # Первое сравнение обоих рёбер идёт по одной начальной строке. Левый обновитель возвращает прежний AF.
    check_slice(code, 0xD445, ['LD A,D', 'LD (#D23F),A', 'LD (#D243),A', 'LD B,D'])
    assert check_slice(code, 0xD46A, ['LD A,(#C23B)', 'ADD A,A', 'LD C,A']) == 0xD46F
    assert not any(r['operation'].startswith(('LD C,', 'LD BC,', 'EXX', 'INC C', 'DEC C', 'POP BC', 'CALL', 'JP', 'JR'))
                   for pc, r in code.items() if 0xD46F <= pc < 0xD4C2)
    for pc, reg, index in ((0xD489, 'B', 'IXL'), (0xD4AA, 'D', 'IYL')):
        pack = ['XOR A'] + ['SRL '+reg, 'RR E', 'RRA']*2 + ['SCF', 'RR '+reg, 'RR E', 'RRA', 'ADD A,C']
        check_slice(code, pc, pack + (['ADD A,#10'] if index == 'IYL' else []) + ['LD '+index+',A'])
    check_slice(code, 0xD4D2, ['LD A,(#D23F)', 'LD (#D27E),SP', 'LD SP,#FFE0', 'JP #D23A'])
    check_slice(code, 0xD23A, ['CP #00', 'JR NC,#D27D', 'CP #00', 'JR NC,#D28C', 'CP #00', 'JR NC,#D282'])
    assert code[0xD282]['operation'] == 'JP #D350'
    assert 0xFFE0 % 32 == 0
    # Три сдвига в нулевой A вводят в старшие биты три младших разряда E.
    for x in range(256):
        a = 0
        for i in range(3):
            a = (a >> 1) | ((x >> i) & 1) << 7
        assert a == (x & 7)*32
        for mode in range(8):
            assert (a+2*mode) % 32 == 2*mode and (a+2*mode+16) % 32 == 2*mode+16


def edge(code, left):
    # При смене ребра пишется только один из двух шагов. Доказываем кратность по всем ветвям.
    begin, end, continuation, low = (0xD28C, 0xD34B, 0xD242, 'C') if left else (0xD350, 0xD40F, 0xD24A, 'E')
    allowed = range(0xD285 if left else 0xD34B, end)
    seen, tails = set(), {}
    pending = [(begin, False, None, ())]
    while pending:
        pc, alt, zeros, stack = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert pc in allowed and len(stack) <= 2
        op = code[pc]['operation']
        following = pc+len(bytes.fromhex(code[pc]['hex']))
        if branch := BRANCH.fullmatch(op):
            target = int(branch[3], 16)
            if branch[1] == 'CALL':
                assert target == 0xD4DF and not alt and not branch[2]
            elif target == continuation:
                assert not alt and not stack and not branch[2] and zeros >= 5
                assert not left or code[pc-2]['operation'] == 'POP AF' and code[pc-1]['operation'] == 'LD D,L'
                tails[pc] = zeros
                continue
            else:
                pending.append((target, alt, zeros, stack))
                if not branch[2]:
                    continue
        elif op == 'EXX':
            alt = not alt
        elif alt:
            if op in ('LD '+low+',#00', 'LD '+low+',#20'):
                zeros = 8 if op.endswith('#00') else 5
            elif op == 'RR '+low:
                # Любой входной перенос меняет только старший бит.
                assert zeros is not None and zeros > 0
                zeros -= 1
            else:
                assert op in ('LD L,A', 'LD H,A', 'RRA', 'SRA A', 'ADD A,#20',
                              'LD B,A', 'LD B,C', 'LD B,#20', 'LD D,A', 'LD D,E', 'LD D,#20')
        elif op.startswith('PUSH '):
            stack += (op[5:],)
        elif op.startswith('POP '):
            assert stack and stack[-1] == op[4:]
            stack = stack[:-1]
        else:
            assert 'IX' not in op and 'IY' not in op and 'SP' not in op and op != 'RET'
            if op in ('LD (#D23F),A', 'LD (#D243),A'):
                assert op == ('LD (#D23F),A' if left else 'LD (#D243),A')
        pending.append((following, alt, zeros, stack))
    assert len(tails) == 5 and set(tails.values()) == {5, 8}
    assert {state[0] for state in seen} == set(code).intersection(allowed)
    return dict(states=len(seen), minimum_low_zero_bits_at_exits=tails)


def row(code):
    # Метка 0 означает 2*N по модулю 32, 16 означает 2*N+16. None означает потерю связи с N.
    pending = [(0xD23A, None, None, None, False)]
    seen, reads, steps = set(), {}, set()
    while pending:
        pc, a, e, l, alt = state = pending.pop()
        if state in seen or pc == 0xD27D:
            continue
        seen.add(state)
        assert len(seen) < 10000
        if pc in (0xD28C, 0xD282):
            assert not alt
            pending.append((0xD242 if pc == 0xD28C else 0xD24A, None, None, None, False))
            continue
        assert 0xD1C0 <= pc < 0xD27D
        op = code[pc]['operation']
        following = pc+len(bytes.fromhex(code[pc]['hex']))
        if pc in OFFSETS:
            assert not alt and l == OFFSETS[pc]
            reads[pc] = l
        if op == 'JP (HL)':
            assert pc == 0xD269 and not alt
            for target in range(0xD1C0, 0xD200, 2):
                pending.append((target, a, e, l, alt))
            continue
        if branch := BRANCH.fullmatch(op):
            assert branch[1] in ('JR', 'JP')
            pending.append((int(branch[3], 16), a, e, l, alt))
            if not branch[2]:
                continue
        elif op == 'EXX':
            alt = not alt
            e = l = None
        elif op.startswith(('ADD IX,', 'ADD IY,')):
            assert alt and op in ('ADD IX,BC', 'ADD IY,DE', 'ADD IX,SP', 'ADD IY,SP')
            steps.add(pc)
        elif op == 'LD A,IXL':
            a = 0
        elif op == 'LD E,IYL':
            e = 16
        elif op == 'LD E,A':
            e = a
        elif op == 'LD L,E':
            l = e
        elif op == 'LD L,A':
            l = a
        elif op == 'INC L':
            l = None if l is None else (l+1) % 32
        elif op == 'EX DE,HL':
            e, l = l, e
        elif op.startswith(('LD A,', 'ADD A,', 'SUB ', 'AND ', 'OR ', 'XOR ', 'EX AF,', 'INC A', 'CPL')):
            a = None
        else:
            assert op.startswith(('LD (', 'CP ')) or op in (
                'INC C', 'INC H', 'RES 1,H', 'INC B', 'LD H,A', 'LD C,A', 'LD B,A') and not (alt and op == 'LD C,A')
        pending.append((following, a, e, l, alt))
    assert reads == OFFSETS and steps == {0xD20F, 0xD228, 0xD22B, 0xD234}
    assert {state[0] for state in seen if state[0] < 0xD27D} == set(code).intersection(range(0xD1C0, 0xD27D))
    return dict(states=len(seen), packed_updates=sorted(steps), offsets_from_twice_mode=reads)


def inspect():
    code, result = inputs()
    initial(code)
    # Делитель не меняет индексные регистры, SP после возврата и теневые шаги.
    for pc in range(0xD4DF, 0xD517, 7):
        assert check_slice(code, pc, ['RL E', 'RLA', 'SUB D', f'JR NC,#{pc+7:04X}', 'ADD A,D']) == pc+7
    assert code[0xD517]['operation'] == 'RET'
    # Адреса первых записей индекса, оба прохода извлекают его до вызова заливки.
    for pc in (0xDC06, 0xDD62):
        check_slice(code, pc, ['LD A,(HL)', 'INC HL'] + ['RRCA']*4 + ['AND #07', 'LD (#C23B),A'])
    result.update(left=edge(code, True), right=edge(code, False), rows=row(code))
    # Для каждого режима расширяем страницы и позиции до всех 16 фаз. Это верхняя граница чтений.
    fields = {n: {base+2*n+offset for base in range(0xC000, 0xC200, 32) for offset in OFFSETS.values()}
              for n in range(8)}
    regular = set().union(*(fields[n] for n in result['incoming_modes']))
    assert len(regular) == 320 and regular.isdisjoint(EXTRA)
    assert fields[5] | fields[6] | fields[7] == EXTRA and len(EXTRA) == 192
    result.update(passed=True, producer_sha256=digest(Path(__file__).read_bytes()),
                  original_D3D_instructions=4086, original_primitive_sources=219, incoming_header_states=3,
                  explicit_and_stack_read_sites=383, regular_mask_address_limit=len(regular),
                  additional_addresses_excluded_under_contracts=len(EXTRA),
                  all_other_banks_IRQ_or_unregistered_entries_covered=False,
                  CPU_execution=False, assembly_executed=False, native_execution=False)
    return result


if __name__ == '__main__':
    result = inspect()
    (REPORTS / 'PreviewMaskIndexFlowInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('D3D, 383 позиции чтения, 7 читателей масок, индексы 0..4 сохраняются при движении обоих рёбер')
