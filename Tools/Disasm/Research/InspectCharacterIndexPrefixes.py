"""Константные IX/IY рядом с ключами и кодами дополнительных маркеров.

Документация: ../../../Docs/AuxiliaryMapPoints.md#раздельная-загрузка-ix-и-iy
"""
from hashlib import sha256
import json

from CheckMapCharacterTextIdentity import ROOT, constant_HL_candidates
from CheckMusic import Simulator, get_registers, PC
from InspectZ80 import decoder
from skoolkit.simutils import IXh, IXl, IYh, IYl


def controls(pair, prefix, registers):
    cases = (
        ('immediate', '{p}217B99', True),
        ('split', '{p}2699{p}2E7B', True),
        ('increment', '{p}217A99{p}23', True),
        ('add', '{p}217A99110100{p}19', True),
        ('copy', '3E99{p}67{p}2E7B', True),
        ('unknown_stack_value', '{p}E1{p}2E7B', False),
        ('control_boundary', '{p}26991800{p}2E7B', False),
    )
    evidence = []
    for name, encoded, supported in cases:
        raw = bytes.fromhex(encoded.format(p=prefix))
        memory = [0] * 65536
        start = 0x6000
        stop = start + len(raw)
        memory[start:stop] = raw
        memory[0x7100:0x7102] = [0, 0x99]
        rows = [dict(address=r.address, operation=r.operation, hex=r.bytes.hex())
                for r in decoder(memory).disassemble(start, stop, 'h')]
        found = constant_HL_candidates([dict(name='Synthetic', instructions=rows)], [], {0x997B},
                                       observed_pair=pair)['candidates']
        assert bool(found) == supported, (pair, name, rows, found)
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(PC=start, SP=0x7100), None, False)
        cpu.run(start, stop)
        high, low = registers
        assert cpu.registers[PC] == stop and 256 * cpu.registers[high] + cpu.registers[low] == 0x997B
        evidence.append(dict(pair=pair, case=name, bytes=raw.hex(), inferred=supported))
    return evidence


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    function_bytes = (reports / 'Functions.json').read_bytes()
    flow, functions = json.loads(flow_bytes), json.loads(function_bytes)
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    physical = {r['slot']: r['offset'] for r in manifest['entries']}
    rows = [r for region in flow for r in region['instructions']]
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        start = physical[row['slot']] + row['offset']
        assert disk[start:start + len(raw)] == raw, row

    targets = set(range(0x997B, 0x99AE)) | set(range(0x9CFD, 0x9D30))
    results = {}
    for pair in ('IX', 'IY'):
        result = constant_HL_candidates(flow, functions, targets, observed_pair=pair)
        results[pair] = dict(candidates=result['candidates'],
                             supported_positions=result['supported_instruction_positions'])
    return dict(passed=True, original_disk_sha256=manifest['sha256'], instructions=len(rows),
                control_flow_sha256=sha256(flow_bytes).hexdigest(),
                function_registry_sha256=sha256(function_bytes).hexdigest(),
                analyzer_sha256=sha256((ROOT / 'Tools/Disasm/Research/CheckMapCharacterTextIdentity.py')
                                       .read_bytes()).hexdigest(),
                targets=sorted(targets), results=results,
                controls=controls('IX', 'DD', (IXh, IXl)) + controls('IY', 'FD', (IYh, IYl)),
                scope='unchanged instructions, straight-line constants, offsets and runtime banks not inferred',
                game_CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = inspect()
    path = ROOT / 'Tools/Disasm/Reports/CharacterIndexPrefixesInspection.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for pair, row in report['results'].items():
        print(pair, row['supported_positions'], [(c['region'], hex(c['value']),
              c['instruction_prefix'][-1]) for c in row['candidates']])
