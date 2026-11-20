"""Прямые и условные явные косвенные писатели трёх параметров ориентации.

Документация: ../../../Docs/PreviewFrame.md#писатели-параметров-ориентации
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT
from CheckPreviewStateDirectWriters import absolute_store


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    targets = {0xCDC7, 0xCDC8, 0xCDC9}
    checked = absolute = 0
    matches = []
    d3d = {}
    # Проверка каждого прямого LD, включая перекрытие старшим байтом соседнего слова.
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            checked += 1
            if group['name'] == 'D3D':
                d3d[row['address']] = row
            decoded = absolute_store(raw)
            textual = re.fullmatch(r'LD\(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'].replace(' ', ''))
            assert decoded == ((int(textual[1], 16), 1 if textual[2] == 'A' else 2) if textual else None)
            if decoded is None:
                continue
            absolute += 1
            address, width = decoded
            overlap = sorted(targets.intersection((address + i) & 65535 for i in range(width)))
            if overlap:
                matches.append(dict(region=group['name'], PC=row['address'], operation=row['operation'],
                                    slot=row['slot'], offset=row['offset'], overlapped_bytes=overlap))
    assert checked == 50957 and absolute == 2514
    assert {row['region'] for row in matches} == {'D3D'}
    assert {row['PC'] for row in matches} == {0xE084, 0xE088, 0xE090, 0xE09A, 0xE0A2, 0xE0AA}
    assert all(0xE07F <= row['PC'] < 0xE0AD for row in matches)

    indirect_bytes = (reports / 'PreviewStateIndirectWritersInspection.json').read_bytes()
    indirect = json.loads(indirect_bytes)
    assert indirect['passed'] and indirect['original_D3D_instructions_checked'] == len(d3d) == 4086
    assert indirect['explicit_indirect_store_sites'] == len(indirect['sites']) == 97
    # Актуальность всех использованных локальных доказательств проверяется без повторения CPU-серий.
    for path, digest in indirect['reused_report_sha256'].items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    sites = []
    seen = set()
    for site in indirect['sites']:
        pc = site['pc']
        assert pc not in seen
        seen.add(pc)
        assert d3d[pc]['operation'] == site['operation']
        low, high = site['domain_inclusive']
        assert 0 <= low <= high <= 65535
        assert not targets.intersection(range(low, high + 1))
        sites.append(dict(PC=pc, operation=site['operation'], domain_inclusive=[low, high],
                          conditions=site['conditions'], evidence=site['evidence'], status=site['status']))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        absolute_store_helper_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckPreviewStateDirectWriters.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), registered_instructions_checked=checked,
        direct_absolute_stores_checked=absolute, target_bytes=sorted(targets), direct_writers=matches,
        all_direct_writers_in_orientation_prefix=True, other_registered_direct_writers_found=False,
        indirect_inventory_report_sha256=sha256(indirect_bytes).hexdigest(),
        indirect_sites=sites, indirect_sites_checked=len(sites),
        reused_report_sha256=indirect['reused_report_sha256'],
        condition_classes=dict(Counter(site['status'] for site in sites)),
        explicit_indirect_writes_avoid_angles_under_each_local_contract=True,
        implicit_stack_external_callees_IRQ_generated_code_or_mutation_exhausted=False,
        unconditional_full_frame_angle_preservation_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'PreviewAngleWritersInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, original_instructions=checked, direct_writers=len(matches),
                         conditional_indirect_domains=len(sites))))


if __name__ == '__main__':
    inspect()
