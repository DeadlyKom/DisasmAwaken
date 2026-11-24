"""Символьные остатки адресов и сохранённые регистры State0A.

Документация: ../../../Docs/ActionWideVectorState.md#ix-владельца-и-кандидата-в-state0a
"""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions']}
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = {row['name']: row for row in json.loads(functions_bytes) if row['region'] == 'Action'}
    census_bytes = (reports / 'WideTargetIndexedStoresInspection.json').read_bytes()
    census = json.loads(census_bytes)
    assert census['passed'] and census['original_disk_sha256'] == manifest['sha256']
    assert census['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert census['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetIndexedStores.py').read_bytes()).hexdigest()
    frame_bytes = (reports / 'WideTargetObjectLoopIXBasesInspection.json').read_bytes()
    frame = json.loads(frame_bytes)
    assert frame['passed'] and frame['original_disk_sha256'] == manifest['sha256']
    assert frame['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert frame['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetObjectLoopIXBases.py').read_bytes()).hexdigest()
    assert frame['abstract_handler_return']['handler_entry_IX_aligned']
    checked = set()

    def body(name):
        owner = functions[name]
        pc = owner['address']
        stop = pc + owner['end_offset'] - owner['offset']
        rows = {}
        while pc < stop:
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            rows[pc] = row
            checked.add(pc)
            pc += len(raw)
        assert pc == stop
        return rows

    sweep = body('SweepClass17AndPrepareSpawn')
    index = body('RecordIndexToAddress')
    assert [row['operation'] for row in index.values()] == [
        'LD L,#00', 'SRL A', 'RR L', 'SRL A', 'RR L', 'ADD A,#A1', 'LD H,A', 'RET']
    for name in ('CountClass3LinksUpToTwo', 'ApplyIndexedDelta'):
        rows = body(name)
        assert not any(row['operation'].startswith(('LD IX', 'ADD IX', 'INC IX', 'DEC IX', 'POP IX',
                                                   'EX (SP),IX', 'CALL ', 'RST ')) for row in rows.values())
        for row in rows.values():
            branch = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(?:\w+),)?#([0-9A-F]{4})', row['operation'])
            if branch:
                assert int(branch[1], 16) in rows
    word_offset = entries[17]['offset'] + 0xEF64 - 0x6000
    assert int.from_bytes(disk[word_offset:word_offset + 2], 'little') == 0xF49C
    sites = [row for row in census['sites'] if row['index_register'] == 'IX'
             and row['source'] == functions['SweepClass17AndPrepareSpawn']['path']]
    assert len(sites) == 3
    stores = {row['PC'] for row in sites}

    def plus(value, delta):
        return None if value is None else (value + delta) & 63

    # Состояние хранит остатки HL/DE и их альтернатив, остаток A и типизированные слова стека.
    pending = [(0xF49C, 'owner', None, None, None, None, None, ())]
    seen = set()
    qualified = set()
    candidate_call_seen = False
    owner_restore_seen = False
    while pending:
        state = pending.pop()
        pc, ix, hl, de, alt_hl, alt_de, a, stack = state
        if pc == 0xF572:
            assert ix == 'owner' and not stack
            continue
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 50000, 'Область символьных состояний требует отдельного уточнения'
        row = sweep[pc]
        op = row['operation']
        if pc in stores:
            assert ix == 'owner' and not stack, (pc, 'Писатель должен использовать владельца вне временной рамки')
            qualified.add(pc)
        if pc == 0xF4B9:
            assert hl == 1 and de == 0
        if op == 'EXX':
            hl, alt_hl, de, alt_de = alt_hl, hl, alt_de, de
        elif op == 'LD HL,#A0C1':
            hl = 1
        elif op == 'LD DE,#0040':
            de = 0
        elif op == 'LD E,#03':
            de = 3
        elif op == 'ADD HL,DE':
            hl = None if hl is None or de is None else (hl + de) & 63
        elif op in ('INC L', 'DEC L'):
            hl = plus(hl, 1 if op == 'INC L' else -1)
        elif op == 'DEC E':
            de = plus(de, -1)
        elif op == 'LD A,L':
            a = hl
        elif op == 'LD L,A':
            hl = a
        elif op.startswith('LD A,') or op == 'RRCA':
            a = None
        elif match := re.fullmatch(r'(ADD A,|SUB )#([0-9A-F]{2})', op):
            a = plus(a, int(match[2], 16) * (1 if match[1] == 'ADD A,' else -1))
        elif op.startswith('AND '):
            a = None
        elif op in ('PUSH HL', 'PUSH DE', 'PUSH IX'):
            register = op[5:]
            if register == 'IX':
                assert pc == 0xF4EC and ix == 'owner'
            value = {'HL': hl, 'DE': de, 'IX': ix}[register]
            stack += ((register, value),)
        elif op.startswith('POP '):
            assert stack
            register, value = stack[-1]
            stack = stack[:-1]
            destination = op[4:]
            if destination == 'IX':
                if pc == 0xF4F0:
                    assert register == 'HL' and value == 0
                    ix = 'candidate'
                else:
                    assert pc == 0xF4F5 and register == 'IX' and value == 'owner'
                    ix = value
                    owner_restore_seen = True
            else:
                assert destination == register and register in ('HL', 'DE')
                if register == 'HL':
                    hl = value
                else:
                    de = value
        elif call := re.fullmatch(r'CALL (?:(?:\w+),)?#([0-9A-F]{4})', op):
            target = int(call[1], 16)
            if target == 0xE6A7:
                hl, a = 0, None
            elif target == 0xEA29:
                assert pc == 0xF4F2 and ix == 'candidate' and stack[-1] == ('IX', 'owner')
                candidate_call_seen = True
                ix, hl, de, alt_hl, alt_de, a = 'unknown', None, None, None, None, None
            else:
                assert target in (0x62CF, 0x638C) and not stack
                hl, de, alt_hl, alt_de, a = None, None, None, None, None
        else:
            assert not op.startswith(('LD IX', 'INC IX', 'DEC IX', 'ADD IX', 'EX (SP),IX',
                                      'LD L,', 'LD HL,', 'LD DE,', 'LD E,', 'INC HL', 'DEC HL',
                                      'INC DE', 'DEC DE', 'INC A', 'DEC A', 'EX DE,HL', 'RST ')), (pc, op)
        branch = re.fullmatch(r'(?:JP|JR) (?:(\w+),)?#([0-9A-F]{4})', op)
        if branch:
            pending.append((int(branch[2], 16), ix, hl, de, alt_hl, alt_de, a, stack))
            if branch[1] is None:
                continue
        else:
            assert not op.startswith(('JP ', 'JR ', 'DJNZ ', 'RET'))
        pending.append((pc + len(bytes.fromhex(row['hex'])), ix, hl, de, alt_hl, alt_de, a, stack))
    assert qualified == stores and candidate_call_seen and owner_restore_seen
    targets = set(census['fixed_and_upper_alias_targets'])
    for base in range(0, 65536, 64):
        assert not targets.intersection((base + row['signed_displacement']) & 65535 for row in sites)
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(), indexed_census_sha256=sha256(census_bytes).hexdigest(),
        dispatch_frame_report_sha256=sha256(frame_bytes).hexdigest(),
        checked_original_instructions=len(checked), abstract_states=len(seen),
        StateCode=0x0A, table_address=0xEF64, entry=0xF49C, exit_boundary=0xF572,
        qualified_sites=sites, count=3, all_local_writers_use_original_owner_IX=True,
        initial_scan_address=0xA0C1, scan_stride=64, candidate_IX_alignment=64,
        temporary_candidate_POP_IX=0xF4F0, effect_call=0xF4F2, owner_restore_POP_IX=0xF4F5,
        effect_IX_preservation_assumed=False, saved_frame_preservation_required=True,
        branch_flags_overapproximated=True, concrete_maximum_three_effects_reproved=False,
        assumptions=['Normal State0A dispatch-frame entry with aligned owner IX and original code/banks',
                     'Normal child call/return protocol, saved words and code intact, stacks do not overlap records',
                     'PrepareLargeEffect may change all modeled registers, but returns to F4F5 without corrupting saved frame',
                     'No IRQ or reentrancy corruption, pointer constants and opcode layout remain original'],
        all_other_entries_or_effect_child_writes_covered=False,
        abstract_fixed_point_completed=True, owner_and_candidate_identity_tags_distinct=True,
        global_record_pool_bound_or_termination_proved=False, global_WideTargetIndex_domain_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetSweepIXBasesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('State0A:', result['abstract_states'], 'abstract states, aligned candidate and three original-owner IX stores')
