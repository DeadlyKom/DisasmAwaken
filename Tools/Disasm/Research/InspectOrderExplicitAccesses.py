"""Явные ссылки на ORDER, станционные источники и возможные верхние псевдонимы.

Документация: ../../../Docs/ActionNewsOrdersAndJumpCost.md#явные-ссылки-на-order-и-совпадения-других-контекстов
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from InspectRenderHeaderAbsoluteAccesses import absolute_operand

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    targets = set(range(0x98C6,0x9906))|set(range(0x9C48,0x9C88))
    targets |= {a+0x4000 for a in targets}
    pointer_targets = targets|{a-1 for a in targets}
    assert absolute_operand(bytes.fromhex('ed43c598'))==('write',0x98C5,2)
    assert absolute_operand(bytes.fromhex('21479c'))==('immediate_word',0x9C47,0)
    assert absolute_operand(bytes.fromhex('c3489c')) is None
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {(g['name'],r['address']):r for g in flow for r in g['instructions']}
    hits,checked = [],0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode,address,width = operand
            touched = ({address}&pointer_targets if mode=='immediate_word' else
                       targets.intersection((address+i)&65535 for i in range(width)))
            if not touched:
                continue
            hit = dict(region=group['name'],PC=row['address'],operation=row['operation'],
                mode=mode,address=address,width=width,numeric_addresses=sorted(touched))
            if mode=='write':
                # У каждого верхнего совпадения устанавливается содержащая целевой байт исходная команда.
                owners = [r for (phase,pc),r in code.items() if phase==group['name']
                          and pc<=address<pc+len(bytes.fromhex(r['hex']))]
                assert len(owners)==1
                owner = owners[0]
                assert address>owner['address']
                assert owner['operation'] in ('LD BC,#0000','LD A,#00','JR #D8FF')
                hit.update(context='original_overlay_instruction_operand',
                    target_instruction_PC=owner['address'],target_instruction=owner['operation'],
                    original_overlay_bank=4 if group['name']=='D3D' else 1)
            elif group['name'] in ('Text','Station'):
                assert address==0x98F6
                hit['context'] = 'station_SecondaryEquipmentData_Quantities_pointer'
            elif group['name']=='Map':
                assert address==0x9905 and row['address']==0xC40F
                hit['context'] = 'pointer_before_StoredMapPointsA_first_record_not_dereferenced_here'
            else:
                assert group['name']=='Intro' and address==0x9900
                hit['context'] = 'Intro_lookup_effect_other_phase'
            hits.append(hit)
    counts = Counter(h['region'] for h in hits)
    assert checked==50959 and counts==dict(Intro=1,Station=1,Text=5,Map=2,Controls=2,D3D=34)
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        decoder_sha256=sha256((Path(__file__).parent/'InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=checked,numeric_candidates=hits,counts_by_region=dict(counts),
        two_byte_overlaps_and_previous_byte_pointer_starts_checked=True,
        original_Action_explicit_operands_to_ORDER_or_aliases_found=False,
        actual_paging_at_overlay_writers_proved=False,
        indirect_block_stack_bytewise_and_computed_references_exhausted=False,
        own_ORDER_algorithm_or_global_unusedness_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/OrderExplicitAccessesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,instructions=result['original_instructions_checked'],
                         candidates=result['counts_by_region'])))
