"""Условные области записей KARTA относительно конечных пар фаз маркеров.

Документация: ../../../Docs/MapMarkerSprites.md#записи-karta-в-конечные-пары-фаз
"""
from hashlib import sha256
import inspect as python_inspect
import json
from pathlib import Path
import re

from InspectInterfaceFlagAccessors import memory_store_kind
from VerifySources import structure_symbols

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    symbols_bytes = (reports / 'Symbols.json').read_bytes()
    symbols = json.loads(symbols_bytes)
    structures = structure_symbols()
    assert structures['FMAPMARKERPHASE'] == 16
    assert [structures['FMAPMARKERPHASE.UNKNOWNTAIL' + str(i)] for i in range(2)] == [14, 15]
    tails, resources = set(), []
    # Проверка всех физических экземпляров и их исходных байтов, нулевое значение не доказывает назначение.
    for name in ('Selected', 'Secondary', 'ActiveAux', 'Cursor', 'Primary', 'Stored'):
        path = ROOT / ('Source/Map/Resources/Marker' + name + '.asm')
        text = path.read_text(encoding='utf-8')
        records = re.findall(r'^Phase([0-7]):\s+FMapMarkerPhase\s*\{([^}]+)\}', text, re.M)
        assert len(records) == 8
        base = symbols['MapMarkerSprites.' + name + '.Phase0']
        for index, (phase, values) in enumerate(records):
            assert int(phase) == index
            raw = bytes(int(value.strip().removeprefix('#'), 16) for value in values.split(','))
            assert len(raw) == 16
            address = base + 16 * index
            assert symbols['MapMarkerSprites.' + name + '.Phase' + phase] == address
            offset = entries[7]['offset'] + address - 0xC000
            assert disk[offset:offset + 16] == raw and raw[14:] == b'\0\0'
            tails.update((address + 14, address + 15))
        resources.append(dict(name=name, address=base, source_sha256=sha256(path.read_bytes()).hexdigest()))
    assert len(tails) == 96
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    evidence_bytes = (reports / 'MapLayoutWriteDomainsInspection.json').read_bytes()
    evidence = json.loads(evidence_bytes)
    assert evidence['passed'] and evidence['original_disk_sha256'] == manifest['sha256']
    assert evidence['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert evidence['producer_sha256'] == sha256((ROOT / 'Tools/Disasm/Research/InspectMapLayoutWriteDomains.py').read_bytes()).hexdigest()
    assert evidence['functions_sha256'] == sha256((reports / 'Functions.json').read_bytes()).hexdigest()
    assert evidence['store_classifier_sha256'] == sha256(python_inspect.getsource(memory_store_kind).encode('utf-8')).hexdigest()
    assert evidence['all_registered_Map_indirect_block_sites_conditionally_accounted_for']
    assert not evidence['remaining_indirect_sites']
    domains = evidence['table_destination_domains']
    # Проверка каждого сохранённого адресного покрытия относительно новых физических целей.
    for domain in domains:
        low, high = domain['destination_interval']
        assert not any(low <= address <= high for address in tails)
    low, high = evidence['offset_loop_destination_interval']
    assert not any(low <= address <= high for address in tails)
    covered = {row['PC'] for domain in domains for row in domain['sites']} | {0xCA3E}
    assert covered == {row['PC'] for row in evidence['excluded_indirect_sites']} and len(covered) == 162
    # Проверка всех абсолютных LD с шириной записи, включая соседние начала слов.
    absolute_count = 0
    for group in json.loads(flow_bytes):
        if group['name'] != 'Map':
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            if memory_store_kind(raw) != 'absolute_data':
                continue
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)', row['operation'])
            assert match
            width = 1 if match[2] == 'A' else 2
            assert not tails.intersection((int(match[1], 16) + i) & 65535 for i in range(width))
            absolute_count += 1
    assert absolute_count == 210
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        symbols_sha256=sha256(symbols_bytes).hexdigest(),
        structs_sha256=sha256((ROOT / 'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
        write_domain_report_sha256=sha256(evidence_bytes).hexdigest(),
        physical_resource_bank=1, resources=resources, tail_CPU_addresses=sorted(tails),
        tail_bytes=96, absolute_LD_positions_excluded=absolute_count,
        indirect_block_positions_conditionally_excluded=len(covered),
        reused_domain_conditions=domains, offset_loop_conditions=evidence['assumptions'],
        reused_domain_proofs_reexecuted=False,
        stack_other_phases_and_generated_writers_exhausted=False,
        arbitrary_indirect_entries_or_broken_domain_conditions_covered=False,
        global_tail_nonuse_or_authorial_purpose_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/MapMarkerWriteDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Map marker tails: 96 original bytes, 210 direct and 162 conditional indirect/block write positions excluded')
