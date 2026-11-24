"""Команды изменения SP в станции и её банковых помощниках.

Документация: ../../../Docs/Interface.md#источники-назначения-sp-в-станционных-модулях
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
REGIONS = {'Station','StationBoot','Text','Map','Help','D3D','StationExit'}


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    inputs = {name:(reports/(name+'.json')).read_bytes() for name in ('ControlFlow','Functions','ModifiedCode')}
    flow,functions,mutations = (json.loads(inputs[name]) for name in ('ControlFlow','Functions','ModifiedCode'))
    code = {(g['name'],r['address']):r for g in flow for r in g['instructions']}
    result = []
    checked = 0
    for (region,pc),row in code.items():
        if region not in REGIONS:
            continue
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)]==raw
        checked += 1
        op = row['operation']
        if not op.startswith(('LD SP,','INC SP','DEC SP')):
            continue
        owners = [f for f in functions if f['region']==region and f['slot']==row['slot']
            and f['offset']<=row['offset']<f['end_offset']]
        assert owners,(region,pc)
        writers = []
        for change in mutations:
            if change.get('target_region',change['region'])!=region:
                continue
            if not set(range(change['target'],change['target']+change['size'])).intersection(range(pc,pc+len(raw))):
                continue
            writer = code[change['region'],change['writer']]
            writer_raw = bytes.fromhex(writer['hex'])
            origin = entries[writer['slot']]['offset']+writer['offset']
            assert disk[origin:origin+len(writer_raw)]==writer_raw
            writers.append(dict(region=change['region'],PC=change['writer'],
                operation=writer['operation'],target=change['target'],size=change['size']))
        immediate = re.fullmatch(r'LD SP,#([0-9A-F]{4})',op)
        if immediate:
            kind = 'modified_immediate' if writers else 'literal_immediate'
            original_value = int(immediate[1],16)
        elif op.startswith('LD SP,('):
            kind,original_value = 'memory_word',None
        elif op=='LD SP,HL':
            kind,original_value = 'HL',None
        else:
            assert op in ('INC SP','DEC SP'),op
            kind,original_value = 'relative_step',None
        result.append(dict(region=region,PC=pc,operation=op,slot=row['slot'],file_offset=row['offset'],
            owners=[dict(name=f['name'],path=f['path']) for f in owners],kind=kind,
            original_immediate=original_value,registered_instruction_writers=writers))
    assert len(result)==38,len(result)
    assert not any(r['original_immediate']==0 and r['kind']=='literal_immediate' for r in result)
    project = next(r for r in result if (r['region'],r['PC'])==('D3D',0xD90C))
    assert project['original_immediate']==0xC600
    assert {w['PC'] for w in project['registered_instruction_writers']}=={0xD842,0xD8A2,0xDA0D}
    assert all((w['target'],w['size'])==(0xD90D,1) for w in project['registered_instruction_writers'])
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],
        input_sha256={name:sha256(value).hexdigest() for name,value in inputs.items()},
        regions=sorted(REGIONS),original_instructions_checked=checked,SP_assignment_sites=len(result),
        kinds=dict(Counter(r['kind'] for r in result)),
        region_counts=dict(Counter(r['region'] for r in result)),sites=result,
        D3D_D90C_operand_range_under_only_registered_writers=[0xC600,0xC6FF],
        D3D_D90C_high_byte_preserved_by_registered_writers=True,
        every_literal_zero_SP_has_registered_instruction_writer=True,
        runtime_values_bank_context_and_global_stack_nonoverlap_proved=False,
        memory_word_producers_not_inferred_from_instruction_writers=True,
        CALL_RET_RST_PUSH_POP_EX_and_hardware_IRQ_stack_effects_not_in_this_inventory=True,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/StationStackAssignmentsInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('passed','SP_assignment_sites','kinds','region_counts')},ensure_ascii=False))
