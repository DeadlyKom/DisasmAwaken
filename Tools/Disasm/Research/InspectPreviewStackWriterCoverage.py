"""Полный реестр инструкций стековой записи D3D и покрытие локальными доказательствами.

Документация: ../../../Docs/PreviewFrame.md#полный-перечень-стековых-писателей
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckIntro import ROOT


def stack_write(raw):
    while raw and raw[0] in (0xDD, 0xFD):
        raw = raw[1:]
    assert raw
    opcode = raw[0]
    if opcode in (0xC5, 0xD5, 0xE5, 0xF5):
        return 'PUSH'
    if opcode == 0xCD or opcode in range(0xC4, 0xFD, 8):
        return 'CALL'
    if opcode & 0xC7 == 0xC7:
        return 'RST'
    if opcode == 0xE3:
        return 'EX_SP'
    return None


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    functions_bytes = (reports / 'Functions.json').read_bytes()
    functions = json.loads(functions_bytes)
    local_bytes = (reports / 'PreviewAngleStackDomainsInspection.json').read_bytes()
    local = json.loads(local_bytes)
    assert local['passed'] and local['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    for name, digest in local['input_report_sha256'].items():
        assert sha256((reports / name).read_bytes()).hexdigest() == digest
    evidence = {}
    for group in local['groups']:
        for row in group['writer_sites']:
            pc = row.get('address', row.get('pc'))
            assert pc not in evidence
            evidence[pc] = group['name']
    inventory, nonimplicit = [], []
    instructions = 0
    # Независимое декодирование опкодов и текста предотвращает пропуск условных CALL и EX (SP).
    for group in flow:
        if group['name'] != 'D3D':
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[6]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            instructions += 1
            kind = stack_write(raw)
            operation = row['operation']
            textual = ('PUSH' if operation.startswith('PUSH ') else
                       'CALL' if operation.startswith('CALL ') else
                       'RST' if operation.startswith('RST ') else
                       'EX_SP' if operation.startswith('EX (SP),') else None)
            assert kind == textual, row
            if kind is None:
                if row['address'] in evidence:
                    nonimplicit.append(dict(PC=row['address'], operation=operation,
                                             local_proof_group=evidence[row['address']]))
                continue
            owners = [owner for owner in functions if owner['region'] == 'D3D'
                      and owner['slot'] == row['slot'] and owner['offset'] <= row['offset'] < owner['end_offset']]
            assert len(owners) == 1
            inventory.append(dict(PC=row['address'], operation=operation, kind=kind,
                source=owners[0]['path'], file_offset=row['offset'],
                conditional_local_proof_group=evidence.get(row['address']),
                pending_local_stack_domain=row['address'] not in evidence))
    assert instructions == 4086 and len(inventory) == 340
    assert nonimplicit == [dict(PC=0xDBBE, operation='LD (#0000),BC', local_proof_group='ProjectPreviewVertex')]
    covered = [row for row in inventory if not row['pending_local_stack_domain']]
    pending = [row for row in inventory if row['pending_local_stack_domain']]
    assert len(covered) == 33 and len(pending) == 307
    source_summary = []
    for source in sorted({row['source'] for row in inventory}):
        rows = [row for row in inventory if row['source'] == source]
        source_summary.append(dict(source=source, stack_sites=len(rows),
            covered_conditionally=sum(not row['pending_local_stack_domain'] for row in rows),
            pending=sum(row['pending_local_stack_domain'] for row in rows)))
    assert len(source_summary) == 35
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        local_angle_stack_report_sha256=sha256(local_bytes).hexdigest(),
        original_D3D_instructions_checked=instructions, potential_stack_write_sites=len(inventory),
        kinds=dict(Counter(row['kind'] for row in inventory)), functions_with_stack_writes=len(source_summary),
        covered_conditionally=len(covered), pending_local_domains=len(pending),
        additional_stack_derived_absolute_stores=nonimplicit,
        function_summary=source_summary, sites=inventory,
        conditional_CALL_counted_even_if_not_taken=True, indirect_JP_or_RET_not_stack_writers=True,
        no_global_stack_safety_or_angle_preservation_claim=True,
        external_functions_IRQ_generated_code_or_operand_mutations_exhausted=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewStackWriterCoverageInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, potential_stack_write_sites=340, covered_conditionally=33,
                         pending_local_domains=307, kinds=result['kinds'])))


if __name__ == '__main__':
    inspect()
