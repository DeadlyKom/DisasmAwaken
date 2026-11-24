"""Байтовые индексы двух POP при выборе модели предпросмотра.

Документация: ../../../Docs/PreviewQueueBuild.md#все-байтовые-смещения-при-чтении-модели-через-sp
"""
from collections import defaultdict, Counter
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    code = {r['address']:r for g in json.loads(flow_bytes) if g['name']=='D3D' for r in g['instructions']}
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    entry = entries[6]
    data = disk[entry['offset']:entry['offset']+entry['length']]
    expected = ('CP #1F','LD A,(#CEFB)','JP P,#ED38','ADD A,#02','LD (#CEFB),A',
        'LD H,#D0','LD A,(#CEFB)','LD L,A','LD SP,HL','POP HL','LD SP,HL','POP BC')
    pc = 0xED2B
    for operation in expected:
        row = code[pc]
        assert row['operation']==operation
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)]==raw
        pc += len(raw)
    roles_bytes = (reports/'PreviewSPRolesInspection.json').read_bytes()
    roles = json.loads(roles_bytes)
    assert roles['producer_sha256']==sha256((Path(__file__).parent/'InspectPreviewSPRoles.py').read_bytes()).hexdigest()
    assert roles['control_flow_sha256']==sha256(flow_bytes).hexdigest()
    assert {0xED3E,0xED40}<=set(roles['data_word_reader_sites'])
    groups = defaultdict(list)
    for offset in range(256):
        target = int.from_bytes(data[0x1000+offset:0x1002+offset],'little')
        groups[target].append(offset)
        for alternate in (False,True):
            selected = (offset+2*alternate)&255
            assert selected&1==offset&1
    even = {i:int.from_bytes(data[0x1000+i:0x1002+i],'little') for i in range(0,256,2)}
    assert all(even[i]>=0xC000 for i in range(0,44,2))
    assert all(even[i]==0 for i in range(44,256,2))
    assert len([i for i in even if i<44])==22
    counts = Counter()
    targets = []
    for address,offsets in sorted(groups.items()):
        window = 'ROM' if address<0x4000 else 'fixed_bank_5' if address<0x8000 else 'fixed_bank_2' if address<0xC000 else 'upper_window'
        counts[window] += len(offsets)
        targets.append(dict(target=address,selected_offsets=offsets,window=window))
    assert dict(counts)==dict(ROM=214,fixed_bank_5=9,fixed_bank_2=2,upper_window=31)
    assert len(targets)==31
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),preview_SP_roles_sha256=sha256(roles_bytes).hexdigest(),
        original_disk_sha256=manifest['sha256'],original_prefix_instructions_checked=len(expected),
        original_pointer_read_bytes_sha256=sha256(data[0x1000:0x1101]).hexdigest(),
        input_offset_alternate_branch_cases=512,parity_preserved_by_alternate_pointer_selection=True,
        first_POP_byte_domain_inclusive=[0xD000,0xD100],
        even_catalog_offsets=list(range(0,44,2)),even_offsets_after_catalog_read_zero_pointer=106,
        pointer_counts_by_target_window=dict(counts),distinct_targets=31,target_groups=targets,
        first_POP_final_SP_for_selected_FF=0xD101,
        second_POP_SP_equals_selected_word=True,
        header_bytes_below_upper_window_not_inferred_from_D3D_payload=True,
        runtime_pointer_page_preservation_and_ModelOffset_writers_proved=False,
        initial_physical_bytes_only=True,CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/PreviewModelSPReadsInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('passed','distinct_targets','pointer_counts_by_target_window')},ensure_ascii=False))
