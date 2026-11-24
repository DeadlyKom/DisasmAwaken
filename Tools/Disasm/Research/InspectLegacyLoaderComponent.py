"""Прямые входы старого загрузчика с разделением дисковых и рабочих адресов.

Документация: ../../../Docs/ControlsLegacyLoadChain.md#входы-в-сохранённый-блок-и-загруженные-адреса
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectRenderHeaderAbsoluteAccesses import absolute_operand

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    folder = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (folder/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions = json.loads((folder/'Functions.json').read_bytes())
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {r['slot']:r for r in manifest['entries']}
    selected = [r for r in functions if r['region']=='Controls' and 0x5E1F<=r['address']<0x5EDB]
    assert len(selected)==4
    internal,external,numeric_loaded,external_memory = [],[],[],[]
    checked = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            checked += 1
            item = dict(region=group['name'],PC=row['address'],operation=row['operation'])
            inside = group['name']=='Controls' and 0x5E1F<=row['address']<0x5EDB
            match = re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',row['operation'])
            if match:
                target = int(match[1],16)
                if 0x5E1F<=target<0x5EDB:
                    (internal if inside else external).append(dict(**item,target=target))
                if 0xDB5D<=target<0xDC19:
                    numeric_loaded.append(dict(**item,target=target,
                        runtime_source_and_paging_context_not_inferred_from_numeric_match=True))
            operand = absolute_operand(raw)
            if not inside and operand and operand[0] in ('read','write'):
                mode,address,width = operand
                touched = [a for a in range(address,address+width) if 0x5E1F<=a<0x5EDB]
                if touched:
                    external_memory.append(dict(**item,mode=mode,addresses=touched))
    assert not external
    assert [(r['region'],r['PC'],r['mode'],r['addresses']) for r in external_memory] == [
        ('ActionBoot',0x4267,'write',[0x5E20,0x5E21]),
        ('ActionBoot',0x426A,'write',[0x5E23]),
        ('Controls',0xDAE0,'write',[0x5E33,0x5E34])]
    previous = [r for g in flow if g['name']=='Controls' for r in g['instructions']
                if r['slot']==23 and r['offset']+len(bytes.fromhex(r['hex']))==0x7F]
    assert len(previous)==1 and previous[0]['operation']=='JP #6000'
    spans = [dict(name=r['name'],file_offset=r['offset'],end_offset=r['end_offset'],
        assumed_worker_entry=r['address'],loaded_CONTROL_address=0xDADE+r['offset']) for r in selected]
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instruction_positions_checked=checked,functions=spans,
        registered_internal_direct_edges=internal,registered_external_direct_edges=external,
        external_absolute_memory_references=external_memory,
        preceding_physical_instruction=dict(PC=previous[0]['address'],operation='JP #6000'),
        numeric_branches_into_loaded_CONTROL_range=numeric_loaded,
        actual_worker_relocation_and_runtime_bank_of_numeric_matches_proved=False,
        indirect_generated_return_or_modified_code_entries_exhausted=False,
        global_unreachability_or_new_unused_classification_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/LegacyLoaderComponentInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Старый загрузчик: внешних прямых входов нет, три внешние записи отделены от вызова')
