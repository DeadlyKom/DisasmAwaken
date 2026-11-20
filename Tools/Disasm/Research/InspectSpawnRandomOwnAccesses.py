"""Собственные обращения BuildRandom, отдельно от внутренних обращений его помощников.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#собственные-обращения-случайного-создателя
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT


def inspect_body(code):
    pending = [(0x79CC, False)]
    seen, visited, reads, writes, calls = set(), set(), set(), set(), set()
    exits, memory_ops = set(), {}
    while pending:
        pc, valid_ix = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        visited.add(pc)
        if pc == 0x79D2:
            assert op == 'POP IX' and code[0x79D0]['operation'] == 'PUSH IY'
            valid_ix = True
        if op == 'RET Z':
            assert pc == 0x79CF and not valid_ix
            exits.add('no_free_record_RET')
        elif op == 'JP #7E89':
            assert valid_ix
            exits.add('FinishSpawnRecord.ReadHeader')
            continue
        elif call := re.fullmatch(r'CALL #([0-9A-F]{4})', op):
            calls.add((pc, int(call[1], 16)))
        elif branch := re.fullmatch(r'JR (NC|Z|C),#([0-9A-F]{4})', op):
            target = int(branch[2], 16)
            assert target > pc
            pending.append((target, valid_ix))
        elif '(' in op:
            load = re.fullmatch(r'LD (A|HL),\(#([0-9A-F]{4})\)', op)
            store = re.fullmatch(r'LD \(#([0-9A-F]{4})\),A', op)
            indexed_load = re.fullmatch(r'LD A,\(IX\+#([0-9A-F]{2})\)', op)
            indexed_store = re.fullmatch(r'LD \(IX\+#([0-9A-F]{2})\),(A|B|H|L|#[0-9A-F]{2})', op)
            assert sum(bool(value) for value in (load, store, indexed_load, indexed_store)) == 1, (pc, op)
            if load:
                start = int(load[2], 16)
                addresses = set(range(start, start + (2 if load[1] == 'HL' else 1)))
                reads.update(addresses)
                kind = 'absolute_read'
            elif store:
                addresses = {int(store[1], 16)}
                writes.update(addresses)
                kind = 'absolute_write'
            else:
                assert valid_ix
                offset = int((indexed_load or indexed_store)[1], 16)
                assert offset < 64
                addresses = {0xA100 + 64 * index + offset for index in range(25)}
                (reads if indexed_load else writes).update(addresses)
                kind = 'record_read' if indexed_load else 'record_write'
            memory_ops[pc] = dict(PC=pc, operation=op, kind=kind, addresses=sorted(addresses))
        else:
            assert 'SP' not in op
            if 'IX' in op:
                assert pc == 0x79D2 and op == 'POP IX'
            assert op.split()[0] in ('PUSH', 'POP', 'LD', 'XOR', 'AND', 'OR', 'ADD', 'SRA', 'RR',
                                    'EX', 'EXX', 'CP', 'BIT', 'NEG', 'DEC', 'INC')
        pending.append((following, valid_ix))
    assert visited == set(code) and exits == {'no_free_record_RET', 'FinishSpawnRecord.ReadHeader'}
    return dict(visited=sorted(visited), abstract_states=len(seen), data_reads=sorted(reads),
                data_writes=sorted(writes), memory_operations=[memory_ops[pc] for pc in sorted(memory_ops)],
                call_sites=[dict(PC=pc, target=target) for pc, target in sorted(calls)], exits=sorted(exits))


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    allocation = next(row for row in manifest['entries'] if row['slot'] == 17)
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
            for row in group['instructions'] if 0x79CC <= row['address'] < 0x7AC6}
    cursor = 0x79CC
    for pc, row in sorted(code.items()):
        raw = bytes.fromhex(row['hex'])
        assert pc == cursor and row['slot'] == 17
        base = allocation['offset'] + row['offset']
        assert disk[base:base + len(raw)] == raw
        cursor += len(raw)
    assert cursor == 0x7AC6
    proof = inspect_body(code)
    expected_calls = {0xE9A1, 0xEB9C, 0xAACC, 0xEB80, 0x6CEF, 0xEBAA, 0xEBB1,
                      0xEBC6, 0xEBB8, 0xEBCD, 0xEB79}
    assert {row['target'] for row in proof['call_sites']} == expected_calls
    parent_bytes = (reports / 'SpawnAlternateGateAccessDomainsInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    ends = set(parent['original_template_low_end_addresses'])
    assert not ends & (set(proof['data_reads']) | set(proof['data_writes']))
    # Проверка отказа при вычисленном адресе вне описанного набора и при потере установки IX.
    for pc, op in ((0x79DF, 'LD (HL),A'), (0x79D2, 'NOP')):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation=op)
        try:
            inspect_body(changed)
        except AssertionError:
            pass
        else:
            raise AssertionError(('negative_control_not_rejected', pc))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), original_instructions_checked=len(code),
        entry=0x79CC, stop_before=0x7E89, result=proof,
        parent_gate_report_sha256=sha256(parent_bytes).hexdigest(), negative_controls_rejected=2,
        template_low_bytes_excluded_from_own_nonstack_data_accesses=True,
        assumptions=['FindReusableRecord возвращает одну из 25 записей A100..A700 либо отказ, маркер A740 сохранён',
            'После присваивания IY в IX все вызванные помощники сохраняют IX, действуют их отдельные договоры',
            'Исходные opcode и переходы сохранны, штатные изменения непосредственных параметров не меняют адреса',
            'CPU-стек не перекрывает таблицу и данные, IRQ/NMI и внешние писатели не вмешиваются'],
        helper_internal_accesses_included=False, finish_spawn_tail_included=False,
        external_helper_preconditions_proved_here=False, global_low_byte_unusedness_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnRandomOwnAccessDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, instructions=len(code), own_memory_sites=len(proof['memory_operations']),
                         calls=len(proof['call_sites']), global_unused=False)))


if __name__ == '__main__':
    inspect()
