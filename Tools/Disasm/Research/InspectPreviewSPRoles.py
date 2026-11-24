"""Фактические роли всех тринадцати LD SP,HL предпросмотра.

Документация: ../../../Docs/Interface.md#арифметический-sp-и-указатели-d3d
"""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    parent_bytes = (reports/'StationStackAssignmentsInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['producer_sha256']==sha256((Path(__file__).parent/'InspectStationStackAssignments.py').read_bytes()).hexdigest()
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    assert sha256(flow_bytes).hexdigest()==parent['input_sha256']['ControlFlow']
    rows = next(g['instructions'] for g in json.loads(flow_bytes) if g['name']=='D3D')
    code = {r['address']:r for r in rows}
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==parent['original_disk_sha256']==manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+len(raw)]==raw
    arithmetic = {0xEB8B,0xEB9E,0xEBC2,0xEBD6,0xEBFB,0xEC0F}
    advance = {0xDBBD,0xDBCC,0xDBD6}
    readers = {0xECB0,0xED3E,0xED40}
    pack = {0xEED3}
    observed = {s['PC'] for s in parent['sites'] if s['region']=='D3D' and s['kind']=='HL'}
    assert observed==arithmetic|advance|readers|pack
    bodies = [r for r in rows if 0xEB10<=r['address']<0xEC28]
    assert bodies[0]['address']==0xEB10
    next_pc = 0xEB10
    writes = []
    for row in bodies:
        assert row['address']==next_pc
        next_pc += len(bytes.fromhex(row['hex']))
        op = row['operation']
        # Проверка отсутствия команд, читающих или записывающих CPU-стек.
        assert op.split()[0] not in {'PUSH','POP','CALL','RST','RET','RETI','RETN','HALT','EI'}
        assert '(SP)' not in op
        if '(' in op:
            assert re.fullmatch(r'LD (?:[A-Z]{1,2},\(#[0-9A-F]{4}\)|\(#[0-9A-F]{4}\),(?:HL|DE))|JP \(IY\)',op),op
        if 'SP' in op:
            assert op in ('LD SP,HL','ADC HL,SP'),op
        if op.startswith('LD ('):
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(?:HL|DE)',op)
            assert match,op
            writes.append(dict(PC=row['address'],address=int(match[1],16),size=2))
    assert next_pc==0xEC28
    assert {w['address'] for w in writes}=={0xEB7C,0xDAF6,0xDA38,0xDA16}
    assert len(writes)==4
    continuations = []
    for i,row in enumerate(rows):
        if not 0xEB7E<=row['address']<0xEC28 or row['operation']!='JP #EB10':
            continue
        expected = row['address']+len(bytes.fromhex(row['hex']))
        assert rows[i-1]['operation']==f'LD DE,#{expected:04X}'
        assert expected in code and 0xEB7E<=expected<0xEC28
        continuations.append(expected)
    assert len(continuations)==9
    assert code[0xEC26]['operation']=='JP (IY)'
    for pc in advance:
        i = rows.index(code[pc])
        assert [r['operation'] for r in rows[i-2:i+1]]==['LD HL,#0009','ADD HL,SP','LD SP,HL']
    assert [code[p]['operation'] for p in (0xED3E,0xED3F,0xED40,0xED41)]==['LD SP,HL','POP HL','LD SP,HL','POP BC']
    assert code[0xEED3]['operation']=='LD SP,HL'
    assert code[0xEED4]['operation']=='PUSH DE'
    sources = ['TransformPreviewCoords','MultiplyPreviewCoordinate','ProjectPreviewVertex','BuildPreviewQueue','InsertPreviewQueue']
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_report_sha256=sha256(parent_bytes).hexdigest(),control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_disk_sha256=manifest['sha256'],original_D3D_instructions_checked=len(rows),
        source_sha256={f'Source/D3D/{name}.asm':sha256((ROOT/f'Source/D3D/{name}.asm').read_bytes()).hexdigest() for name in sources},
        LD_SP_HL_sites=13,arithmetic_sum_sites=sorted(arithmetic),
        projected_output_advance_sites=sorted(advance),data_word_reader_sites=sorted(readers),
        queue_node_pack_sites=sorted(pack),multiply_continuations=continuations,
        arithmetic_body_stack_memory_operations=0,arithmetic_body_fixed_word_writes=writes,
        arithmetic_SP_value_does_not_select_memory_until_external_continuation_under_no_IRQ=True,
        original_opcodes_valid_continuations_no_IRQ_NMI_and_no_reentry_required=True,
        readers_pointer_ranges_or_all_other_stack_domains_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/PreviewSPRolesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('passed','LD_SP_HL_sites','arithmetic_body_stack_memory_operations')},ensure_ascii=False))
