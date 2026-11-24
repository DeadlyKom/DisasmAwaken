"""Пересечения условных блочных назначений с полётными индексами игрока.

Документация: ../../../Docs/ActionTransferredPlayerFields.md#блочные-назначения-и-контекст-перехода
"""
from hashlib import sha256
import json
from pathlib import Path

from StationLegacyReturnPublication import inspect_delta

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    historical = ROOT/'Tools/Disasm/Reports/FlightBlockWritesInspection.json'
    previous = historical.read_bytes()
    proof = json.loads(previous)
    delta = inspect_delta()
    assert proof['passed'] and delta['previous_full_registries_reconstructed_byte_identically']
    assert proof['control_flow_sha256']==delta['previous_control_flow_sha256']
    assert proof['source_script_sha256']==sha256((ROOT/'Tools/Disasm/Research/InspectFlightBlockWrites.py').read_bytes()).hexdigest()
    assert proof['original_disk_sha256']==delta['original_disk_sha256']
    assert historical.read_bytes() == previous
    targets = {0x9BCB,0x9BCC,0xDBCB,0xDBCC}
    rows = []
    for row in proof['sites']:
        certificate = row['ordinary_entry_destination_certificate']
        if certificate is None:
            continue
        if 'range_end_exclusive' in certificate:
            first,end = certificate['range_end_exclusive']
            touched = sorted(t for t in targets if first<=t<end)
        elif 'virtual_range_end_exclusive' in certificate:
            first,end = certificate['virtual_range_end_exclusive']
            touched = sorted(t for t in targets if first<=t<end)
        else:
            assert 'addresses' in certificate
            touched = sorted(targets & set(certificate['addresses']))
        rows.append(dict(region=row['region'],PC=row['PC'],operation=row['operation'],
            potentially_touched_numeric_addresses=touched,certificate=certificate))
    assert len(rows)==62
    assert [(r['region'],r['PC'],r['potentially_touched_numeric_addresses']) for r in rows
            if r['potentially_touched_numeric_addresses']] == [('Action',0x423E,[0x9BCB,0x9BCC])]
    raw_flow = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow = json.loads(raw_flow)
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    entries = {r['slot']:r for r in manifest['entries']}
    current = {(g['name'],r['address']):r for g in flow for r in g['instructions']}
    for site in proof['sites']:
        row = current[site['region'],site['PC']]
        assert row['hex'].lower()==site['original_hex'].lower() and row['operation']==site['operation']
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw
    station_exit = {r['address']:r for g in flow if g['name']=='StationExit' for r in g['instructions']}
    prefixes = ((0x4222,0x422B,0x4248,0x5CDD,9), (0x4237,0x4240,0x4000,0x9BBD,512))
    for start,pc,source,destination,count in prefixes:
        expected = [f'LD HL,#{source:04X}',f'LD DE,#{destination:04X}',f'LD BC,#{count:04X}','LDIR']
        for address,operation in zip((start,start+3,start+6,pc),expected):
            row = station_exit[address]
            assert row['operation']==operation
            data = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(data)]==data
        rows.append(dict(region='StationExit',PC=pc,operation='LDIR',
            potentially_touched_numeric_addresses=sorted(t for t in targets if destination<=t<destination+count),
            certificate=dict(prefix_start=start,HL=source,DE=destination,BC=count,
                range_end_exclusive=[destination,destination+count],original_prefix_entry_required=True)))
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_producer_sha256=proof['source_script_sha256'],
        historical_parent_report_sha256=sha256(previous).hexdigest(),
        old_control_flow_reconstructed_byte_identically=True,all_68_original_block_sites_rechecked=True,
        historical_parent_report_preserved=True,
        original_disk_sha256=proof['original_disk_sha256'],
        control_flow_sha256=sha256(raw_flow).hexdigest(),
        ordinary_sites_checked=64,ordinary_destination_rows=rows,
        ordinary_sites_excluding_index_destinations=62,
        overlapping_ordinary_sites=[dict(region='Action',PC=0x423E,length=481),
                                    dict(region='StationExit',PC=0x4240,length=512)],
        inactive_temporary_wrapper_sites_not_reclassified=[r['PC'] for r in proof['sites']
            if r['ordinary_entry_destination_certificate'] is None],
        ordinary_certificates_are_conditions_not_global_reachability=True,
        odd_model_indices_stack_generated_scalar_and_DMA_writes_exhausted=False,
        CPU_execution=False,inherited_CPU_evidence_scope='8_original_PANEL_profiles_in_historical_parent',
        assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/TransferredIndexBlockWritesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('64 условные области, два восстановления индексов, прежний отчёт сохранён')
