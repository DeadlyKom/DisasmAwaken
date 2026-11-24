"""Явные адреса тела NEWS, совпадения иных фаз и банков сохранены отдельно.

Документация: ../../../Docs/StationNewsTransfer.md#явные-адреса-тела-и-совпадения-других-контекстов
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectRenderHeaderAbsoluteAccesses import absolute_operand

ROOT = Path(__file__).resolve().parents[3]
TARGETS = set(range(0x98C0,0x98C6)) | set(range(0x9C42,0x9C48))
TARGETS |= {a+0x4000 for a in TARGETS}


def inspect():
    folder = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (folder/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    # Проверка словной записи, пересекающей начало тела, и отличия указателя от доступа памяти.
    assert absolute_operand(bytes.fromhex('ed43bf98')) == ('write',0x98BF,2)
    assert absolute_operand(bytes.fromhex('31439c')) == ('immediate_word',0x9C43,0)
    assert absolute_operand(bytes.fromhex('c3429c')) is None
    pointer_targets = TARGETS | {(a-1)&65535 for a in TARGETS}
    hits, checked = [], 0
    code = {}
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked += 1
            code[group['name'],row['address']] = row
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode,address,width = operand
            touched = ({address}&pointer_targets if mode=='immediate_word' else
                       TARGETS.intersection((address+i)&65535 for i in range(width)))
            if touched:
                hits.append(dict(region=group['name'],PC=row['address'],operation=row['operation'],
                    mode=mode,address=address,width=width,
                    touched_or_pointed_numeric_addresses=sorted(touched)))
    assert [(s['region'],s['PC']) for s in hits] == [
        ('Station',0x9AEF),('D3D',0xD595),('D3D',0xD770),
        ('D3D',0xD79B),('D3D',0xD7C2),('D3D',0xD7ED)]
    assert hits[0]['operation'] == 'LD SP,#9C43'
    hits[0]['context'] = 'station_ISR_stack_top_numeric_match_to_Action_NEWS_in_other_phase'
    assert code['D3D',0xD8C0]['operation'] == 'LD A,#00'
    for row in hits[1:]:
        assert row['operation'] == 'LD (#D8C1),A'
        row['context'] = 'D3D_LD_A_immediate_operand_in_bank4_if_original_page_selected'
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        decoder_source_sha256=sha256((Path(__file__).parent/'InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
        original_instruction_positions_checked=checked, target_numeric_addresses=sorted(TARGETS),
        two_byte_overlaps_and_previous_byte_pointer_starts_checked=True,
        numeric_candidates=hits, other_original_explicit_memory_or_immediate_word_uses_found=False,
        actual_paging_at_all_D3D_entries_proved=False,
        indirect_block_stack_computed_and_bytewise_pointer_uses_exhausted=False,
        own_NEWS_algorithm_or_global_unusedness_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/NewsBodyExplicitAccessesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,instructions=result['original_instruction_positions_checked'],
                         numeric_candidates=len(result['numeric_candidates']))))
