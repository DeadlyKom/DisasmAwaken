"""Сохранность исходного префикса индексного писателя по реестру самомодификации.

Документация: ../../../Docs/ActionWideVectorState.md#сохранность-префикса-индексного-писателя
"""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    registry_bytes = (reports / 'ModifiedCode.json').read_bytes()
    evidence_bytes = (reports / 'WideTargetRecordTailReadsVerification.json').read_bytes()
    evidence = json.loads(evidence_bytes)
    assert evidence['passed'] and evidence['original_disk_sha256'] == manifest['sha256']
    assert evidence['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert evidence['source_script_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckWideTargetRecordTailReads.py').read_bytes()).hexdigest()
    writer = evidence['index_writer']
    assert writer['passed'] and writer['entry'] == 0x7DAE
    assert writer['written_values'] == list(range(8))
    assert writer['cases_by_path'] == dict(no_write=256, write=65280)
    assert writer['zero_count_preserves_all_previous_index_values']
    # Проверка всех исходных байтов префикса, включая смещение IX и opcode записи.
    entries = {row['slot']: row for row in manifest['entries']}
    code = {row['address']: row for group in json.loads(flow_bytes)
            if group['name'] == 'Action' for row in group['instructions']}
    checked = []
    pc = 0x7DAE
    while pc < 0x7DC4:
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        checked.append(dict(PC=pc, operation=row['operation'], original_hex=row['hex']))
        pc += len(raw)
    assert pc == 0x7DC4 and code[0x7DC1]['hex'].lower() == 'dd7726'
    # Проверка пересечения всего префикса зарегистрированными записями всех программных фаз.
    hits = [row for row in json.loads(registry_bytes)
            if row['target'] < 0x7DC4 and row['target'] + row.get('size', 1) > 0x7DAE]
    assert not hits
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        modified_code_sha256=sha256(registry_bytes).hexdigest(),
        retained_CPU_report_sha256=sha256(evidence_bytes).hexdigest(),
        fixed_physical_code_bank=5, prefix_interval_end_exclusive=[0x7DAE, 0x7DC4],
        original_instructions=checked, all_registered_phase_overlaps=hits,
        indexed_store_PC=0x7DC1, indexed_store_displacement=0x26,
        retained_written_values=writer['written_values'], retained_no_write_cases=256,
        retained_write_cases=65280, zero_count_preserves_old_index=True,
        retained_CPU_profiles_reexecuted=False,
        unregistered_indirect_block_stack_and_external_code_writers_exhausted=False,
        active_record_base_and_all_other_index_writers_proved=False,
        global_WideTargetIndex_domain_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetWriterCodeInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('WideTargetIndex: original 7DAE..7DC3 prefix verified, no registered code mutations, retained 65536 profiles current')
