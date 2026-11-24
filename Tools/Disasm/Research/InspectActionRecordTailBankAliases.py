"""Буквальные обращения к возможным псевдонимам хвостов объектов в окне банка 2.

Документация: ../../../Docs/ActionObjectRecords.md#верхнее-окно-и-буквальные-псевдонимы-хвостов
"""
from collections import Counter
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
    action = disk[entries[17]['offset']:entries[17]['offset']+entries[17]['length']]
    assert len(action)==0xA000
    targets = {0xE100+64*i+j for i in range(26) for j in range(0x27,0x40)}
    previous = {0xE126+64*i for i in range(26)}
    pairs = r'(?:HL|DE|BC|SP|IX|IY)'
    accesses, pointers = [],[]
    counts = Counter()
    phases = {'ActionBoot','Action','Controls','ThreeD','Voxel'}
    for group in json.loads(flow_bytes):
        if group['name'] not in phases:
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            counts[group['name']] += 1
            operation = row['operation']
            if operation.startswith(('IN ','OUT ')):
                continue
            width = 2 if re.fullmatch(r'LD '+pairs+r',\(#[0-9A-F]{4}\)|LD \(#[0-9A-F]{4}\),'+pairs,operation) else 1
            # Проверка обоих байтов абсолютного словного обращения, включая начало перед хвостом.
            for match in re.finditer(r'\(#([0-9A-F]{4})\)',operation):
                address = int(match[1],16)
                touched = sorted(targets.intersection(range(address,address+width)))
                if not touched:
                    continue
                item = dict(region=group['name'],PC=row['address'],operation=operation,width=width,
                    possible_fixed_addresses=[a-0x4000 for a in touched],required_target_bank=2)
                if row['address']>=0xC000:
                    # Сравнение с исходным содержимым фиксированного банка, доступным по этому же PC в окне банка 2.
                    bank2_offset = row['address']-0xC000+0x2000
                    mirror = action[bank2_offset:bank2_offset+len(raw)]
                    item.update(initial_bank2_opcode_bytes=mirror.hex(),original_opcode_bytes=raw.hex(),
                                original_instruction_matches_initial_bank2=mirror==raw)
                else:
                    item['code_below_switchable_window'] = True
                accesses.append(item)
            match = re.fullmatch(r'LD '+pairs+r',#([0-9A-F]{4})',operation)
            if match and int(match[1],16) in targets|previous:
                pointers.append(dict(region=group['name'],PC=row['address'],operation=operation,
                                     required_target_bank=2))
    assert sum(counts.values())==25702 and len(targets)==650
    upper = [row for row in accesses if row['PC']>=0xC000]
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=dict(counts),absolute_access_candidates=accesses,
        immediate_pointer_candidates=pointers,possible_alias_bytes=len(targets),
        fixed_code_candidates=len(accesses)-len(upper),upper_code_candidates=len(upper),
        upper_candidates_with_different_initial_bank2_opcodes=sum(
            not row['original_instruction_matches_initial_bank2'] for row in upper),
        initial_fixed_bank2_bytes_from_ACTION_load=True,
        current_runtime_bank2_modifications_or_paging_at_candidates_proved=False,
        numeric_alias_does_not_prove_actual_object_tail_access=True,
        indirect_indexed_block_stack_and_ROM_accesses_exhausted=False,
        complete_tail_usage_graph_proved=False,CPU_execution=False,assembly_executed=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/ActionRecordTailBankAliasesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('fixed_code_candidates','upper_code_candidates',
        'upper_candidates_with_different_initial_bank2_opcodes')}))
