"""Прямые входы в ReverseScaledVector и совпадения адресов станционного кода.

Документация: ../../../Docs/ActionVectorReverse.md#единственный-прямой-вызов-и-банковый-контекст
"""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    source_bytes = (reports/'SourceMap.json').read_bytes()
    source = json.loads(source_bytes)
    references,checked = [],0
    action_code = {}
    for group in json.loads(flow_bytes):
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            checked += 1
            if group['name']=='Action':
                action_code[row['address']] = row
            # Проверка всех непосредственных чисел, а не только распознанных CALL.
            if any(0x6EDE<=int(m[1],16)<0x6F1D for m in re.finditer(r'#([0-9A-F]{4})',row['operation'])):
                segment = next(s for s in source if s['slot']==row['slot'] and s['kind']=='code'
                               and s['offset']<=row['offset']<s['offset']+s['length'])
                assert segment['origin']+row['offset']-segment['offset']==row['address']
                references.append(dict(region=group['name'],PC=row['address'],operation=row['operation'],
                    slot=row['slot'],file_offset=row['offset'],source_path=segment['path']))
    assert checked==50959
    action_refs = [r for r in references if r['region']=='Action']
    assert len(action_refs)==1 and (action_refs[0]['PC'],action_refs[0]['operation'])==(0xE54E,'CALL #6EDE')
    assert action_refs[0]['file_offset']==0x854E
    assert action_refs[0]['source_path']=='Source/Action/ReverseCloseRecordState.asm'
    other = [r for r in references if r['region']!='Action']
    assert [(r['region'],r['PC'],r['operation']) for r in other]==[
        ('Station',0x6EB6,'JP NZ,#6F14'),('Station',0x6ED3,'JP #6F14'),
        ('Station',0x6F3F,'JP #6F14'),('Station',0x6FA2,'JP #6F14')]
    # Проверка отсутствия продолжения из непосредственно предшествующей исходной инструкции.
    assert action_code[0x6EDD]['operation']=='RET'
    assert action_code[0x6EDD]['offset']+1==action_code[0x6EDE]['offset']
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_map_sha256=sha256(source_bytes).hexdigest(),registered_instructions_checked=checked,
        all_immediate_references_to_body=references,Action_direct_CALL_count=1,
        Action_registered_immediate_entries_into_interior=0,
        previous_original_instruction=dict(PC=0x6EDD,operation='RET'),
        caller_in_original_ACTION_upper_window=True,caller_expected_original_bank=0,
        caller_file_offset_equals_PC_minus_6000=True,
        normal_direct_CALL_does_not_change_paging=True,
        original_code_placement_and_no_external_paging_required=True,
        Station_numeric_targets_have_other_code_owner=True,
        indirect_constructed_ROM_or_runtime_modified_entries_exhausted=False,
        call_reachability_or_global_function_entry_bank_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/ReverseVectorBankContextInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,instructions=result['registered_instructions_checked'],
                         direct_calls=result['Action_direct_CALL_count'])))
