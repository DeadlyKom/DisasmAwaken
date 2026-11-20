"""Область SP двух секторных проходов Map при всех геометрических ветвях.

Документация: ../../../Docs/MapMarkerSprites.md#стек-секторных-проходов-карты
"""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import ROOT


BRANCH = re.compile(r'(JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]+)')


def walk(code, start, stop):
    # Состояние содержит PC, SP и оба B, EXX выбирает текущий набор без потери счётчика.
    pending = [(start, None, 0, None, None)]
    seen, stack_values, reads, exits = set(), set(), set(), set()
    pop_sites = defaultdict(set)
    while pending:
        pc, sp, bank, b0, b1 = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 100000, ('Неограниченный обход', start)
        if sp is not None:
            stack_values.add(sp)
        if pc == stop:
            exits.add(sp)
            continue
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        counters = [b0, b1]
        targets = [following]
        if branch := BRANCH.fullmatch(operation):
            mnemonic, condition, target = branch.groups()
            target = int(target, 16)
            if mnemonic == 'DJNZ':
                assert counters[bank] is not None, ('Неизвестный B', pc)
                counters[bank] = (counters[bank] - 1) & 255
                targets = [target if counters[bank] else following]
            else:
                targets = [target, following] if condition else [target]
        elif operation == 'EXX':
            bank ^= 1
        elif operation.startswith('LD BC,#'):
            counters[bank] = int(operation.split('#')[1], 16) >> 8
        elif operation.startswith('LD B,#'):
            counters[bank] = int(operation.split('#')[1], 16)
        elif operation == 'LD B,A':
            counters[bank] = None
        elif operation.startswith('LD SP,#'):
            assert sp is None, ('Новая подмена внутри заимствованного SP', pc)
            sp = int(operation.split('#')[1], 16)
        elif operation == 'POP HL':
            assert sp is not None
            reads.update((sp, (sp + 1) & 65535))
            pop_sites[pc].add(sp)
            sp = (sp + 2) & 65535
        else:
            # Неучтённые изменения стека, B, BC и косвенные переходы не считаются нейтральными.
            assert not operation.startswith(('PUSH ', 'POP ', 'RET', 'RST', 'CALL', 'HALT',
                'LD B,', 'LD BC,', 'INC B', 'DEC B', 'INC SP', 'DEC SP', 'EX (SP)',
                'LD SP,', 'JP ', 'JR ', 'DJNZ ', 'RL B', 'RR B', 'SLA B', 'SRA B',
                'SRL B', 'RLC B', 'RRC B', 'SET ', 'RES ')), (pc, operation)
            assert 'SP' not in operation or operation == 'ADD HL,SP', (pc, operation)
        for target in targets:
            pending.append((target, sp, bank, *counters))
    assert exits and None not in exits
    hardware_words = {address for sp in stack_values
                      for address in ((sp - 2) & 65535, (sp - 1) & 65535)}
    return dict(states=len(seen), visited_pcs=len({state[0] for state in seen}),
                SP_interval=[min(stack_values), max(stack_values)],
                POP_read_interval=[min(reads), max(reads)],
                potential_hardware_PC_interval=[min(hardware_words), max(hardware_words)],
                exit_SP=sorted(exits),
                POP_sites=[dict(PC=pc, words=len(values), first_SP=min(values), last_SP=max(values))
                           for pc, values in sorted(pop_sites.items())]), reads, hardware_words


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    rows = next(group['instructions'] for group in json.loads(flow_bytes) if group['name'] == 'Map')
    code = {row['address']: row for row in rows}
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    resources = set(range(0xCDC3, 0xD0C3))
    results = []
    for name, start, stop, first in (
            ('DrawMapScene', 0xC173, 0xC22D, 0xF1FE),
            ('BuildVisibleMapPoints', 0xC510, 0xC5B5, 0xF200)):
        result, reads, hardware = walk(code, start, stop)
        assert result['exit_SP'] == [0xF600]
        assert result['SP_interval'] == [first, 0xF600]
        assert reads == set(range(first, 0xF600))
        assert hardware == set(range(first - 2, 0xF600))
        assert not (reads | hardware).intersection(resources)
        results.append(dict(name=name, start=start, stop_before_SP_restore=stop, **result))
    # Контроль неизвестного источника SP, такой код нельзя принять за доказанный секторный указатель.
    altered = dict(code)
    altered[0xC176] = dict(code[0xC176], operation='LD SP,HL')
    try:
        walk(altered, 0xC173, 0xC22D)
    except AssertionError:
        rejected = True
    else:
        raise AssertionError('Не отвергнута неизвестная подмена SP')
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
                  control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  verified_Map_instructions=len(rows), profiles=results,
                  unknown_SP_negative_control_rejected=rejected,
                  all_geometric_branch_outcomes_included=True,
                  both_B_register_sets_tracked=True, data_arithmetic_evaluated=False,
                  original_control_flow_and_counter_opcodes_required=True,
                  external_code_or_counter_corruption_excluded=True,
                  IRQ_delivered=False, whole_Map_stack_domain_proved=False,
                  global_marker_tail_nonuse_proved=False,
                  assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/MapSectorStackDomainInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, profiles=results)


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False))
