"""Блочные назначения полётных фаз относительно WideTargetIndex.

Документация: ../../../Docs/ActionWideVectorState.md#блочные-записи-в-индекс
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectFlightBlockWrites import block_transfer

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    inputs = {}

    def report(name):
        raw = (reports / name).read_bytes()
        inputs[name] = sha256(raw).hexdigest()
        value = json.loads(raw)
        assert value['passed'] and value['original_disk_sha256'] == manifest['sha256']
        return value

    absolute = report('WideTargetAbsoluteStoresInspection.json')
    assert absolute['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectWideTargetAbsoluteStores.py').read_bytes()).hexdigest()
    assert absolute['structs_sha256'] == sha256((ROOT / 'Includes/Structs/Include.inc').read_bytes()).hexdigest()
    evidence = report('FlightBlockWritesInspection.json')
    assert evidence['source_script_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectFlightBlockWrites.py').read_bytes()).hexdigest()
    assert evidence['decoder_crosscheck_source_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectInterfaceFlagAccessors.py').read_bytes()).hexdigest()
    assert evidence['child_copy_pointer_checker_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectActionClassCodeWriters.py').read_bytes()).hexdigest()
    assert evidence['PANEL_block_domain_checker_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/CheckPanelBlockWrites.py').read_bytes()).hexdigest()
    assert evidence['existing_alias_report_sha256'] == sha256((reports / 'ReuseByteModelCopyAliasesVerification.json').read_bytes()).hexdigest()
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    assert evidence['control_flow_sha256'] == absolute['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert evidence['functions_sha256'] == sha256((reports / 'Functions.json').read_bytes()).hexdigest()
    code = {group['name']: {row['address']: row for row in group['instructions']} for group in json.loads(flow_bytes)}
    entries = {row['slot']: row for row in manifest['entries']}
    targets = {row['address'] for row in absolute['targets']}
    assert len(targets) == 26
    targets |= {address + 0x4000 for address in targets}
    checked, unbounded = [], []
    # Проверка каждой блочной инструкции и адресного покрытия, условия исходного доказательства сохраняются.
    for site in evidence['sites']:
        row = code[site['region']][site['PC']]
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw and block_transfer(raw) is not None
        certificate = site['ordinary_entry_destination_certificate']
        if certificate is None:
            assert site['source'] == 'Source/Controls/RunTemporaryModule.asm'
            unbounded.append(dict(phase=site['region'], PC=site['PC'], operation=site['operation']))
            continue
        if 'addresses' in certificate:
            assert not targets.intersection(certificate['addresses'])
        else:
            interval = certificate.get('range_end_exclusive', certificate.get('virtual_range_end_exclusive'))
            assert interval is not None
            low, high = interval
            assert 0 <= low < high <= 65536
            assert not any(low <= address < high for address in targets)
        checked.append(dict(phase=site['region'], PC=site['PC'], operation=site['operation'],
                            conditional_destination_certificate=certificate))
    assert len(checked) == 62 and len(unbounded) == 6
    assert {row['PC'] for row in unbounded} == {0xDAF5, 0xDB08, 0xDB13, 0xDB1B, 0xDB3B, 0xDB58}
    assert evidence['temporary_module_marked_unused_status_unchanged']
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        input_report_sha256=inputs, target_bank=2, fixed_and_upper_alias_targets=sorted(targets),
        block_inventory=68, conditionally_disjoint_positions=checked,
        conditionally_disjoint_count=62, unbounded_positions_in_previously_unused_module=unbounded,
        unused_module_status_not_reproved_or_changed=True,
        unbounded_copies_not_counted_as_address_exclusions=True,
        LDI_BC_zero_and_repeated_BC_zero_semantics_retained_in_parent=True,
        assumptions='Every retained destination certificate requires its original entry, code, pointers, count and no-interference contracts',
        parent_symbolic_and_PANEL_CPU_proofs_reexecuted=False,
        indirect_scalar_stack_generated_and_disk_DMA_writers_exhausted=False,
        global_WideTargetIndex_domain_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/WideTargetBlockStoresInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('WideTargetIndex: 62 conditional block exclusions, 6 unbounded positions in previously unused RunTemporaryModule')
