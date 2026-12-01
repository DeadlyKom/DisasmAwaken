"""Нестековые записи четырёх прямых нижних помощников KARTA.

Документация: ../../../Docs/ClipCases.md#нестековые-записи-нижних-помощников-karta
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectInterfaceFlagAccessors import memory_store_kind
from InspectGlyphPixelWriteDomain import inspect as prove_pixels, inspect_setup as prove_setup

ROOT = Path(__file__).resolve().parents[3]
BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]{4})')
GLYPH = 0xAE8D
TARGETS = {0xDE39, 0xDF39}


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    flow, functions = json.loads(flow_bytes), json.loads(functions_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    code = {row['address']: row for group in flow if group['name'] == 'Station' for row in group['instructions']}
    map_code = {row['address']: row for group in flow if group['name'] == 'Map' for row in group['instructions']}
    roots, edges, indirect = set(), [], []
    # Поиск всех прямых числовых передач из Map за его размеченную область.
    for pc, row in sorted(map_code.items()):
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        branch = BRANCH.fullmatch(row['operation'])
        if branch and int(branch[3], 16) not in map_code:
            target = int(branch[3], 16)
            assert 0x6000 <= target < 0xC000 and target in code
            roots.add(target)
            edges.append(dict(PC=pc, operation=row['operation'], target=target))
        elif row['operation'].startswith(('JP (', 'RST ')):
            indirect.append(dict(PC=pc, operation=row['operation']))
    assert roots == {0xA390, 0xA9F3, GLYPH, 0xBC01} and len(edges) == 7
    names = {row['address']: row['name'] for row in functions if row['region'] == 'Station'}
    assert {root: names[root] for root in roots} == {
        0xA390: 'SkipLfRecords', 0xA9F3: 'StepSignatureKey', GLYPH: 'DrawGlyph', 0xBC01: 'PrintWord'}

    profiles, all_data_addresses, covered = [], set(), set()
    # Перебор всех ветвей с прямыми CALL/JP, DrawGlyph заменяется отдельным доказанным доменом записей.
    for root in sorted(roots - {GLYPH}):
        pending, seen, writes, stack, glyph_edges = [root], set(), [], [], []
        while pending:
            pc = pending.pop()
            if pc == GLYPH or pc in seen:
                continue
            assert 0x6000 <= pc < 0xC000 and pc in code
            seen.add(pc)
            row = code[pc]
            raw, operation = bytes.fromhex(row['hex']), row['operation']
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            following = pc + len(raw)
            kind = memory_store_kind(raw)
            if kind == 'absolute_data':
                match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|BC|DE|HL|SP|IX|IY)', operation)
                assert match
                address, width = int(match[1], 16), 1 if match[2] == 'A' else 2
                destinations = [(address + n) & 65535 for n in range(width)]
                assert all(0x4000 <= value < 0xC000 for value in destinations)
                all_data_addresses.update(destinations)
                writes.append(dict(PC=pc, operation=operation, destinations=destinations))
            elif kind == 'implicit_stack':
                stack.append(dict(PC=pc, operation=operation))
            else:
                assert kind is None, (pc, operation, kind)
            branch = BRANCH.fullmatch(operation)
            if branch:
                mnemonic, condition, target = branch.groups()
                target = int(target, 16)
                if target == GLYPH:
                    glyph_edges.append(pc)
                pending.append(target)
                if mnemonic in ('CALL', 'DJNZ') or condition:
                    pending.append(following)
            elif operation == 'RET':
                pass
            elif operation.startswith('RET '):
                pending.append(following)
            else:
                assert not operation.startswith(('CALL ', 'JP ', 'JR ', 'RST ', 'OUT ', 'HALT', 'RETI', 'RETN'))
                pending.append(following)
        covered.update(seen)
        profiles.append(dict(root=root, name=names[root], visited_positions=len(seen),
            data_writes=writes, stack_positions_not_given_address_domains=stack,
            DrawGlyph_call_or_tail_sites=sorted(glyph_edges)))
    assert all_data_addresses == set(range(0x631C, 0x6320))
    assert len(covered) == 185

    # Повторный запуск двух прежних доказательств, их исходные отчёты не переписываются.
    pixel_bytes = (reports / 'GlyphPixelWriteDomainInspection.json').read_bytes()
    setup_bytes = (reports / 'GlyphSetupWriteDomainInspection.json').read_bytes()
    pixel, setup = json.loads(pixel_bytes), json.loads(setup_bytes)
    assert json.loads(json.dumps(prove_pixels())) == pixel
    assert json.loads(json.dumps(prove_setup())) == setup
    assert pixel['passed'] and setup['passed']
    assert pixel['original_disk_sha256'] == setup['original_disk_sha256'] == manifest['sha256']
    assert pixel['control_flow_sha256'] == setup['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert pixel['pixel_write_domain_inclusive'] == [0x4000, 0x57FF]
    assert setup['nonpixel_written_addresses'] == [0x6320, 0xAF0A, 0xAF0B]
    assert setup['reused_pixel_proof_sha256'] == sha256(pixel_bytes).hexdigest()
    all_data_addresses.update(setup['nonpixel_written_addresses'])
    nonpixel_names = {'DrawGlyph', 'ReturnGlyph', 'GlyphHeightError', 'GlyphWidthError',
                      'GlyphOriginXError', 'GlyphOriginYError', 'GlyphBottomError'}
    owners = [row for row in functions if row['region'] == 'Station' and row['name'] in nonpixel_names]
    nonpixel_code = [row for row in code.values() if any(owner['offset'] <= row['offset'] < owner['end_offset'] for owner in owners)]
    assert len(owners) == 7 and len(nonpixel_code) == setup['original_nonpixel_instructions_checked']
    assert not any(row['operation'].startswith('OUT ') for row in nonpixel_code)
    kernels = [row for row in functions if row['region'] == 'Station'
               and re.fullmatch(r'(?:Draw|Split)Glyph(?:Shift|Edge)[0-7]', row['name'])]
    assert len(kernels) == 30
    assert all(0x6000 <= row['address'] < row['address'] + row['end_offset'] - row['offset'] <= 0xC000
               for row in kernels)
    assert all(0x6000 <= row['address'] < 0xC000 for row in nonpixel_code)
    assert not TARGETS.intersection(all_data_addresses)
    assert not any(0x4000 <= target <= 0x57FF for target in TARGETS)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_bytes).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        glyph_producer_sha256=sha256(Path(__file__).with_name('InspectGlyphPixelWriteDomain.py').read_bytes()).hexdigest(),
        glyph_pixel_report_sha256=sha256(pixel_bytes).hexdigest(), glyph_setup_report_sha256=sha256(setup_bytes).hexdigest(),
        direct_Map_external_edges=edges, lower_helpers=profiles,
        fixed_lower_positions_physically_checked=len(covered),
        glyph_30_kernel_bodies_and_7_nonpixel_bodies_are_below_C000=True,
        nonpixel_data_addresses=sorted(all_data_addresses), pixel_data_interval=[0x4000, 0x57FF],
        physical_KARTA_target_bank=1, targets=sorted(TARGETS),
        conditional_nonstack_writes_of_four_helpers_exclude_both_targets=True,
        glyph_address_proofs_reexecuted=True, glyph_prefix_CPU_setup_cases=setup['setup_cases'],
        full_DrawGlyph_CPU_run_in_this_check=False,
        required_glyph_assumptions=setup['assumptions'],
        alternate_KernelPrefix_JP_to_ReturnGlyph_can_only_remove_pixel_and_dispatch_writes=True,
        other_modified_KernelPrefix_or_dispatch_targets_covered=False,
        Map_indirect_branches_not_resolved_here=indirect,
        callee_stack_addresses_reads_ROM_IRQ_NMI_other_phases_exhausted=False,
        main_helpers_assumptions=['Original fixed lower Station code, intact returns and normal entry at the four named roots',
            'DrawGlyph uses original ULA and route tables and its valid FGlyphFrame contract',
            'No reentry, IRQ/NMI, external writers or changed opcodes outside documented operands'],
        global_unused_bits_or_authorial_purpose_proved=False,
        CPU_execution_scope='existing glyph setup prefixes only, not complete KARTA execution',
        assembly_executed=False, native_execution=False)
    (reports / 'MapLowerHelperWriteDomainInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('7 прямых передач, 4 помощника, 185 нижних инструкций, 7 непиксельных байтов, bitmap 4000..57FF')
    return result


if __name__ == '__main__':
    inspect()
