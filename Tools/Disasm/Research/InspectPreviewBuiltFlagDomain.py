"""Обязательный порядок формирования Flags на путях построения нового узла.

Документация: ../../../Docs/PreviewQueueBuild.md#обязательный-порядок-формирования-flags
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from PreviewModelGroups import records

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'


def walk(code):
    pending, seen, incoming, packed = [(0xEC28, False, False)], set(), {}, set()
    while pending:
        pc, seeded, joined = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        if pc == 0xEEEE:
            continue
        assert pc in code
        row = code[pc]
        op = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if pc == 0xECAE:
            seeded = joined = False
        if pc == 0xED07:
            assert op == 'LD (#CEFA),A'
            seeded, joined = True, False
        if pc == 0xED49:
            assert op == 'LD (HL),A' and seeded and not joined
            joined = True
        if pc in (0xEE24, 0xEEE7):
            assert seeded and joined, ('uninitialized_Flags', pc)
            if pc == 0xEEE7:
                assert op == 'LD HL,(#CEFA)'
                packed.add(state)
        if pc == 0xED0E:
            assert op == 'JP #EB7E'
            assert code[0xED0A]['operation'] == 'LD IY,#ED11'
            targets = [0xED11]
        elif pc in (0xED5B, 0xEDC3, 0xEDFC):
            assert op == f'JR #{pc:04X}'
            targets = [pc + 2 + 6 - scale for scale in range(1, 7)]
        elif branch := re.fullmatch(r'(JP|JR) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op):
            targets = [int(branch[3], 16)] + ([following] if branch[2] else [])
        else:
            assert not op.startswith(('JP ', 'JR ', 'CALL ', 'RET', 'RST ', 'DJNZ ', 'HALT'))
            targets = [following]
        for target in targets:
            assert target in code or target == 0xEEEE, (hex(pc), hex(target))
            incoming.setdefault(target, set()).add(pc)
            pending.append((target, seeded, joined))
    assert packed == {(0xEEE7, True, True)}
    assert incoming[0xED07] == {0xED04, 0xED06}
    assert incoming[0xED04] == {0xED02} and incoming[0xED06] == {0xED04}
    return dict(abstract_states=len(seen), visited_positions=len({pc for pc, _, _ in seen}),
        pack_states=sorted(packed), seed_predecessors=sorted(incoming[0xED07]))


def catalog_flag_domain(code, d3d):
    """Обе ветви выбора для каждой физической пары каталога."""
    first, end = 0xD000, 0xD02C
    assert [(pc, code[pc]['operation']) for pc in code if 0xED2B <= pc <= 0xED41] == [
        (0xED2B, 'CP #1F'), (0xED2D, 'LD A,(#CEFB)'), (0xED30, 'JP P,#ED38'),
        (0xED33, 'ADD A,#02'), (0xED35, 'LD (#CEFB),A'), (0xED38, 'LD H,#D0'),
        (0xED3A, 'LD A,(#CEFB)'), (0xED3D, 'LD L,A'), (0xED3E, 'LD SP,HL'),
        (0xED3F, 'POP HL'), (0xED40, 'LD SP,HL'), (0xED41, 'POP BC')]
    pairs = []
    values = set()
    for offset in range(0, end - first, 4):
        choices = []
        for high_range, delta in (([0, 30], 2), ([31, 127], 0)):
            selected = offset + delta
            model = records(d3d, selected)
            flags = [one_axis | (model['scale_flags'] & 0x80) for one_axis in (0, 1)]
            values.update(flags)
            choices.append(dict(third_result_high_range=high_range, pointer_address=first + selected,
                model_address=model['pointer'], raw_header=[model['size'], model['scale_flags']],
                flags_by_one_axis=flags))
        assert choices[0]['model_address'] == choices[1]['model_address']
        pairs.append(dict(pair_offset=offset, choices=choices))
    return dict(pairs=pairs, flags=sorted(values),
                unique_headers=len({choice['model_address'] for pair in pairs for choice in pair['choices']}))


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 6)
    flow_raw = (REPORTS / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_raw) if group['name'] == 'D3D'
            for row in group['instructions'] if 0xEC28 <= row['address'] <= 0xEEEE}
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        start = entry['offset'] + row['offset']
        assert disk[start:start + len(raw)] == raw
    assert [code[pc]['operation'] for pc in (0xED02, 0xED04, 0xED06)] == [
        'LD A,#01', 'JR Z,#ED07', 'XOR A']
    assert [code[pc]['operation'] for pc in (0xED42, 0xED43, 0xED45, 0xED48, 0xED49)] == [
        'LD A,B', 'AND #80', 'LD HL,#CEFA', 'OR (HL)', 'LD (HL),A']
    dependencies = {}
    for name in ('PreviewFlagWriteDomainsInspection.json', 'PreviewFlagStackDomainsInspection.json'):
        raw = (REPORTS / name).read_bytes()
        evidence = json.loads(raw)
        assert evidence['passed'] and evidence['control_flow_sha256'] == sha256(flow_raw).hexdigest()
        assert evidence['original_disk_sha256'] == manifest['sha256']
        dependencies[name] = sha256(raw).hexdigest()
    proof = walk(code)
    d3d = disk[entry['offset']:entry['offset'] + entry['length']]
    catalog = catalog_flag_domain(code, d3d)
    assert catalog['flags'] == [0, 1] and catalog['unique_headers'] == 10
    changed_d3d = bytearray(d3d)
    first_header = catalog['pairs'][0]['choices'][0]['model_address']
    changed_d3d[first_header - 0xC000 + 1] |= 0x80
    control = catalog_flag_domain(code, changed_d3d)
    assert control['flags'] == [0, 1, 128, 129]
    assert all(choice['flags_by_one_axis'] == [128, 129] for choice in control['pairs'][0]['choices'])
    rejected = 0
    for pc in (0xED04, 0xED45):
        changed = dict(code)
        changed[pc] = dict(code[pc], operation='JP #EE24')
        try:
            walk(changed)
        except AssertionError:
            rejected += 1
        else:
            raise AssertionError(('missed_seed_or_join_bypass', pc))
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        dependency_report_sha256=dependencies, proof=proof, permitted_built_Flags=[0, 1, 128, 129],
        original_catalog=catalog, catalog_header_bit7_control_detected=True,
        every_reached_new_node_pack_requires_seed_then_header_join=True,
        TransformPreviewCoords_returns_to_saved_IY_and_preserves_Flags_required=True,
        original_code_saved_SP_nonoverlap_and_local_write_domain_preconditions_required=True,
        configured_scale_exponents=list(range(1, 7)), conditional_paths_both_explored=True,
        queue_termination_actual_all_callers_and_IRQ_safety_proved=False,
        arbitrary_Insert_or_Render_entry_input_Flags_restricted=False,
        unallocated_old_nodes_cleared=False, global_unused_bits_proved=False,
        negative_controls_rejected=rejected, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (REPORTS / 'PreviewBuiltFlagDomainInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Built Flags: every reached pack has seed then header join; 2 bypass controls rejected')
