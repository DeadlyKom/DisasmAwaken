"""Прямые пути кадра между возвратом рисования и обработкой PendingRecord.

Документация: ../../../Docs/ActionRecordLinkEvent.md#порядок-обработки-в-кадре-и-ранние-выходы
"""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {r['address']: r for g in flow if g['name'] == 'Action' for r in g['instructions']}
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    assert code[0xA87D]['operation'] == 'CALL #E020'
    assert code[0xA8E8]['operation'] == 'CALL #635B'
    checked = []
    for pc in sorted(code):
        if not 0xA87D <= pc <= 0xA8E8:
            continue
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)] == raw
        checked.append(pc)
    pending, seen, edges, calls, escapes = [0xA880], set(), [], [], []
    while pending:
        pc = pending.pop()
        if pc in seen or pc == 0xA8E8:
            continue
        assert 0xA880 <= pc < 0xA8E8
        seen.add(pc)
        row = code[pc]
        op = row['operation']
        next_pc = pc+len(bytes.fromhex(row['hex']))
        assert not op.startswith(('RET', 'RST', 'DJNZ'))
        jump = re.fullmatch(r'(JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
        if jump:
            target = int(jump[3], 16)
            assert jump[2], 'unexpected unconditional escape'
            if target == 0x6054:
                escapes.append(dict(PC=pc, operation=op, target=target))
            else:
                assert pc < target <= 0xA8E8
                edges.append([pc, target])
                pending.append(target)
        elif op.startswith('CALL '):
            assert re.fullmatch(r'CALL #[0-9A-F]{4}', op)
            calls.append(dict(PC=pc, operation=op))
        else:
            assert not op.startswith(('JP', 'JR', 'CALL'))
        assert pc < next_pc <= 0xA8E8
        edges.append([pc, next_pc])
        pending.append(next_pc)
    assert {e['PC'] for e in escapes} == {0xA88D, 0xA895, 0xA8A7}
    assert len(seen) == len([pc for pc in code if 0xA880 <= pc < 0xA8E8])
    assert all(b > a for a, b in edges)
    assert code[0xA883]['operation'] == 'LD A,#01'
    assert code[0xA885]['operation'] == 'LD (#E310),A'
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_positions_physically_checked=len(checked), local_positions=len(seen),
        render_call=0xA87D, render_return=0xA880, gate_closing_store=0xA885,
        consumer_call=0xA8E8, consumer_return=0xA8EB, calls_assumed_to_return_normally=calls,
        local_forward_edges=edges, early_noise_exits=sorted(escapes, key=lambda r:r['PC']),
        direct_local_return_or_backedge_before_consumer=False,
        all_paths_end_at_consumer_or_noise_if_children_return=True,
        child_nonlocal_exits_or_pointer_memory_preservation_proved=False,
        entire_frame_or_next_frame_executed=False, CPU_execution=False,
        IRQ_NMI_covered=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/PendingRecordFrameOrderInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, positions=result['local_positions'],
                         early_exits=len(result['early_noise_exits']))))
