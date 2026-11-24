"""Явные обращения к точке прицела и условный диапазон двух её писателей.

Документация: ../../../Docs/ActionAimFollow.md#условный-диапазон-точки-и-управление
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectRenderHeaderAbsoluteAccesses import absolute_operand

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    flow_bytes = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    targets = {0x9B19, 0x9B1A, 0xDB19, 0xDB1A}
    sites, checked = [], 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)] == raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None or operand[0] not in ('read', 'write'):
                continue
            mode, address, width = operand
            if targets.intersection((address+i)&65535 for i in range(width)):
                sites.append(dict(region=group['name'], PC=row['address'],
                                  operation=row['operation'], mode=mode))
    writers = [(s['region'], s['PC']) for s in sites if s['mode'] == 'write']
    assert writers == [('Action', 0xE044), ('Action', 0xE3BD)] and len(sites) == 9
    action = {r['address']:r for g in flow if g['name'] == 'Action' for r in g['instructions']}
    assert disk[entries[17]['offset']+0x3B19:entries[17]['offset']+0x3B1B] == bytes.fromhex('772b')
    recenter = [action[pc]['operation'] for pc in sorted(action) if 0xE020 <= pc <= 0xE044]
    assert recenter == ['LD A,#00','AND A','JR NZ,#E047','LD HL,(#9B19)',
        'LD A,L','SUB #77','NEG','JR Z,#E036','INC L','OR A','JP P,#E036',
        'DEC L','DEC L','LD A,H','SUB #2B','NEG','JR Z,#E044','INC H',
        'OR A','JP P,#E044','DEC H','DEC H','LD (#9B19),HL']
    tail = [action[pc]['operation'] for pc in sorted(action) if 0xE3A2 <= pc <= 0xE3BD]
    assert tail == ['LD HL,(#9B19)','LD A,L','SUB C','NEG','INC A','JR Z,#E3AD',
        'DEC A','SRA A','ADD A,L','LD L,A','LD A,H','SUB E','NEG','INC A',
        'JR Z,#E3B9','DEC A','SRA A','ADD A,H','LD H,A','LD (#9B19),HL']
    for pc, operation in {0xE37D:'CP #10', 0xE37F:'JP NC,#E40F',
            0xE383:'CP #10', 0xE385:'JP NC,#E40F',
            0xE392:'ADD A,#77', 0xE39F:'ADD A,#2B'}.items():
        assert action[pc]['operation'] == operation
    axes = []
    for center in (119, 43):
        first, last = center-15, center+15
        cases = 0
        for old in range(first, last+1):
            # Расчёт одного шага возврата внутри проверяемого интервала.
            recentered = old+(old < center)-(old > center)
            assert first <= recentered <= last
            for target in range(first, last+1):
                difference = (target-old)&255
                if difference == 255:
                    difference = 0
                signed = difference-256 if difference & 128 else difference
                updated = (old+(signed//2))&255
                assert first <= updated <= last
                cases += 1
        axes.append(dict(center=center, interval=[first,last], follow_pairs=cases,
                         recenter_inputs=last-first+1))
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instruction_positions_checked=checked, explicit_accesses=sites,
        upper_bank2_numeric_aliases_conservatively_included=True, axes=axes,
        initial_position_must_equal_original_center=True,
        only_original_recenter_and_follow_writers_and_valid_operands_required=True,
        indirect_block_stack_generated_and_modified_writers_excluded=False,
        all_game_lifetimes_or_absolute_writer_reachability_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/AimPointWriterBoundsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, explicit_accesses=len(result['explicit_accesses']),
                         axes=result['axes'])))
