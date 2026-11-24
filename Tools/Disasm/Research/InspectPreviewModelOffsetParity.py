"""Происхождение чётного смещения в исходной цепочке выбора модели.

Документация: ../../../Docs/PreviewSetup.md#чётность-смещения-и-граница-каталога
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    code = {r['address']:r for g in flow if g['name']=='D3D' for r in g['instructions']}
    writers = []
    checked = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)]==raw
            checked += 1
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),([A-Z]{1,2}|#[0-9A-F]{2,4})',row['operation'])
            if match:
                target = int(match[1],16)
                width = 2 if match[2] in ('HL','DE','BC','SP','IX','IY') else 1
                if {0xCDC6,0xCEFB}.intersection(range(target,target+width)):
                    writers.append(dict(region=group['name'],PC=row['address'],operation=row['operation']))
    assert checked==50959
    assert [(w['region'],w['PC']) for w in writers]==[('D3D',p) for p in (0xE150,0xECEF,0xED35,0xEEFF)]
    def fragment(pc,operations):
        result = []
        for operation in operations:
            row = code[pc]
            assert row['operation']==operation
            result.append(row)
            pc += len(bytes.fromhex(row['hex']))
        return result
    setup = fragment(0xE145,('LD A,#00','ADD A,#00','ADD A,A','ADD A,A','DEC B',
        'JR NZ,#E150','ADD A,#1C','LD (#CDC6),A','RET'))
    copy = fragment(0xECED,('POP HL','LD A,L','LD (#CEFB),A'))
    alternate = fragment(0xED33,('ADD A,#02','LD (#CEFB),A'))
    pack = fragment(0xEEE7,('LD HL,(#CEFA)','PUSH HL','JP #ECAE'))
    unpack = fragment(0xEEF9,('PUSH HL','INC L','LD E,(HL)','INC L','LD D,(HL)','INC L','LD (#CEFA),DE'))
    frequencies = Counter()
    for row in range(256):
        for base in range(256):
            for special in (False,True):
                value = (4*((row+base)&255)+28*special)&255
                assert value&3==0
                assert value==4*((row+base+7*special)&63)
                assert value+2<=254
                frequencies[value] += 1
                assert ((value+2)&255)&1==0
    assert set(frequencies)==set(range(0,256,4))
    assert sum(frequencies.values())==131072
    assert all((((selector-1)&255)==0)==(selector==1) for selector in range(256))
    entry = entries[6]
    assert disk[entry['offset']+0xDC6]==0 and disk[entry['offset']+0xEFB]==0
    valid_original_offsets = {4*i+alternate for i in range(11) for alternate in (0,2)}
    assert valid_original_offsets==set(range(0,44,2))
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),original_disk_sha256=manifest['sha256'],
        original_registered_instructions_checked=checked,absolute_overlapping_writers=writers,
        setup_prefix=setup,object_to_working_copy=copy,alternate_pointer_add=alternate,
        word_pack=pack,word_unpack=unpack,
        row_base_special_branch_cases=131072,selector_branch_values_checked=256,
        setup_result_values=sorted(frequencies),setup_result_always_multiple_of_four=True,
        alternate_pointer_selection_preserves_even_parity=True,
        effective_model_number_formula='(RowOperand + BaseOperand + 7 * special_selector_one) AND 3F',
        selected_FF_and_odd_offsets_excluded_under_chain_assumptions=True,
        valid_model_numbers=list(range(11)),valid_catalog_offsets=sorted(valid_original_offsets),
        catalog_bounds_not_implied_by_parity=True,
        assumptions=['original command bytes except row/base immediate data operands',
            'normal object and node field alignment and preservation of copied ModelOffset bytes',
            'no other direct indirect block stack interrupt or external writers during the chain'],
        all_ModelOffset_writers_or_native_index_reachability_exhausted=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/PreviewModelOffsetParityInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('passed','original_registered_instructions_checked','row_base_special_branch_cases')},ensure_ascii=False))
