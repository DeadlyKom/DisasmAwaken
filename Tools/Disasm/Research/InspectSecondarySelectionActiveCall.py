"""Исключение буквального R при условной сохранности исходного MarketScript.

Документация: ../../../Docs/UnaryModes.md#поле-r-в-активном-вызове-с-irq
"""
from hashlib import sha256
import json
from pathlib import Path

from StationLegacyReturnPublication import inspect_delta

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    path = ROOT/'Tools/Disasm/Reports/MarketScriptSecondaryTokenInspection.json'
    data = path.read_bytes()
    proof = json.loads(data)
    digest = lambda path:sha256((ROOT/path).read_bytes()).hexdigest()
    assert proof['inspection_script_sha256'] == digest('Tools/Disasm/Research/InspectMarketScriptSecondaryToken.py')
    assert proof['source_sha256'] == digest(proof['source'])
    assert proof['original_disk_sha256'] == digest('Tools/Disasm/Disk/original.trd')
    delta = inspect_delta()
    assert delta['previous_full_registries_reconstructed_byte_identically']
    # Проверка допускает только две версии, различающиеся доказанной публикацией двух RET.
    writer_flow = proof['registered_writer_inspection']['control_flow_sha256']
    assert writer_flow in (delta['previous_control_flow_sha256'], delta['control_flow_sha256'])
    # Проверка неизменности конкретных исходников, используемых составным доказательством.
    maps = [proof['other_command_writes']['source_sha256'],
        proof['active_call_preservation']['expression_engine_source_sha256'],
        proof['assignment_final_field_store_domains']['original_expression_storage_bound']['remaining_reader_proof']['source_sha256']]
    checked = {}
    for mapping in maps:
        for source,expected in mapping.items():
            assert digest(source) == expected,source
            checked[source] = expected
    for row in proof['assignment_final_field_store_domains']['verified_functions'].values():
        assert digest(row['source']) == row['source_sha256'],row['source']
        checked[row['source']] = row['source_sha256']
    irq = proof['active_call_IRQ_extension']
    for file_key,hash_key in (('stationary_IRQ_proof','stationary_IRQ_proof_sha256'),
                              ('paging_window_proof','paging_window_proof_sha256')):
        assert digest(irq[file_key]) == irq[hash_key],irq[file_key]
    assert proof['active_call_preservation']['script_preserved_until_normal_return_or_W_handoff_under_conditions']
    assert irq['IRQ_preserves_physical_LANG_code_tables_expression_buffers_and_script']
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    script = disk[proof['disk_offset']:proof['disk_offset']+proof['length']]
    assert sha256(script).hexdigest() == proof['script_bytes_sha256']
    assert len(script)==1161 and script[-1]==0 and script.count(b'R')==0
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(row for row in manifest['entries'] if row['slot']==5)
    binding = disk[entry['offset']+0xA64:entry['offset']+0xA67]
    assert binding == bytes.fromhex('52A7C1')
    assert proof['other_command_writes']['selected_unary_symbols']==['K']
    return dict(passed=True,producer_sha256=digest('Tools/Disasm/Research/InspectSecondarySelectionActiveCall.py'),
        original_disk_sha256=proof['original_disk_sha256'],
        preservation_report='Tools/Disasm/Reports/MarketScriptSecondaryTokenInspection.json',
        preservation_report_sha256=sha256(data).hexdigest(),verified_source_sha256=checked,
        current_control_flow_sha256=delta['control_flow_sha256'],
        preservation_control_flow_sha256=writer_flow,
        old_control_flow_reconstruction_verified=True,
        original_R_count=0,unary_binding_address=0xCA64,handler=0xC1A7,
        unchanged_original_stream_cannot_dispatch_R=True,
        literal_R_exclusion_inherits_active_call_preservation_with_IRQ=True,
        inherited_conditions=irq['conditions'],scope=irq['scope'],
        proof_models_reexecuted=False,CPU_execution=False,
        direct_entries_other_scripts_other_SkimmerIndex_writers_excluded=False,
        SkimmerIndex_globally_constant_or_speed_fields_unused_proved=False,
        assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/SecondarySelectionActiveCallInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Исходный R отсутствует, привязка и составные зависимости проверены')
