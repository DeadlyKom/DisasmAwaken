"""Физический реестр всех индексных записей исходного ACTION и его загрузчика.

Документация: ../../../Docs/ActionObjectRecords.md
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT


def destination(raw):
    """Возвращает регистр, знаковое смещение и позицию его байта для индексной записи."""
    cursor, register = 0, None
    while cursor < len(raw) and raw[cursor] in (0xDD, 0xFD):
        register = 'IX' if raw[cursor] == 0xDD else 'IY'
        cursor += 1
    if register is None or cursor + 1 >= len(raw):
        return None
    opcode = raw[cursor]
    writes = (opcode in (0x34, 0x35, 0x36) or
              0x70 <= opcode <= 0x77 and opcode != 0x76 or
              opcode == 0xCB and cursor + 2 < len(raw) and not 0x40 <= raw[cursor + 2] < 0x80)
    if not writes:
        return None
    value = raw[cursor + 1]
    return register, value if value < 128 else value - 256, cursor + 1


def linked_index_sources(sites, flow):
    """Источники всех исходных IX/IY-записей #0B, без предположения о базе."""
    code = {row['address']: row for group in flow if group['name'] == 'Action'
            for row in group['instructions']}
    groups = {
        'record_filter_result': (0x6562, 0x657B, 0x65C2, 0x65F4, 0x6623),
        'candidate_list_or_retained_choice': (0xE930, 0xF150, 0xF2A1, 0xF6C5),
        'parent_LinkedIndex': (0xE905,),
        'parent_Phase0OrLink': (0xF47D,),
        'converted_record_address': (0xE832, 0xF592),
        'LinkOverride_except_FF': (0x6631,),
        'zero_after_XOR': (0x6117, 0x7900),
    }
    kinds = {pc: kind for kind, pcs in groups.items() for pc in pcs}
    expected_prefixes = {
        0x6562: (0x655E, ('CALL #E729', 'RET Z', 'LD (IX+#0B),A')),
        0x657B: (0x6577, ('CALL #E70D', 'RET Z', 'LD (IX+#0B),A')),
        0x65C2: (0x65BE, ('CALL #E745', 'RET Z', 'LD (IX+#0B),A')),
        0x65F4: (0x65F0, ('CALL #E745', 'RET Z', 'LD (IX+#0B),A')),
        0x6623: (0x661F, ('CALL #E6E2', 'RET Z', 'LD (IX+#0B),A')),
        0xE930: (0xE929, ('CALL #E9C2', 'LD (IX+#0A),#0E', 'LD (IX+#0B),A')),
        0xF150: (0xF149, ('CALL #E9C2', 'LD (IX+#0A),#0E', 'LD (IX+#0B),A')),
        0xF2A1: (0xF29A, ('CALL #E9C2', 'LD (IX+#0A),#0E', 'LD (IX+#0B),A')),
        0xF6C5: (0xF6C2, ('CALL #E9C2', 'LD (IX+#0B),A')),
        0xE905: (0xE902, ('LD A,(IX+#0B)', 'LD (IY+#0B),A')),
        0xF47D: (0xF476, ('LD A,(IX+#0D)', 'LD (IY+#15),#FF', 'LD (IY+#0B),A')),
        0xE832: (0xE82D, ('POP HL', 'CALL #E6C7', 'POP HL', 'LD (IY+#0B),A')),
        0xF592: (0xF58F, ('CALL #E6B5', 'LD (IY+#0B),A')),
    }
    rows = []
    for site in sites:
        if site['displacement'] != 0x0B:
            continue
        pc = site['PC']
        source = (ROOT / site['source']).read_text(encoding='utf-8')
        if pc == 0x6943:
            assert 'FActionWideVector.Component2.Byte3' in source
            rows.append(dict(PC=pc, source=site['source'], operation=site['operation'],
                field='FActionWideVector.Component2.Byte3', value_source='H',
                LinkedIndex_writer=False))
            continue
        assert 'FActionRecord.LinkedIndex' in source
        literal = re.fullmatch(r'LD \((?:IX|IY)\+#0B\),#([0-9A-F]{2})', site['operation'])
        kind = 'literal' if literal else kinds[pc]
        row = dict(PC=pc, source=site['source'], operation=site['operation'],
            field='FActionRecord.LinkedIndex', LinkedIndex_writer=True, value_source=kind)
        if pc in expected_prefixes:
            cursor, expected = expected_prefixes[pc]
            prefix = []
            for operation in expected:
                instruction = code[cursor]
                assert instruction['operation'] == operation
                prefix.append(instruction)
                cursor += len(bytes.fromhex(instruction['hex']))
            assert prefix[-1]['address'] == pc
            row['value_source_prefix'] = prefix
        if literal:
            value = int(literal[1], 16)
            assert value in (0x1A, 0xFF)
            row['value'] = value
        elif kind == 'zero_after_XOR':
            # Проверка непрерывного пути от XOR A допускает только загрузки,
            # сохраняющие A, поэтому ноль не выводится из одного имени функции.
            sequence = sorted((r for address, r in code.items() if address <= pc),
                              key=lambda r: r['address'])
            zero = max(i for i, r in enumerate(sequence) if r['operation'] == 'XOR A')
            prefix = sequence[zero:]
            for prior, following in zip(prefix, prefix[1:]):
                assert prior['address'] + len(bytes.fromhex(prior['hex'])) == following['address']
            assert all(r['operation'].startswith('LD ') and not r['operation'].startswith('LD A,')
                       for r in prefix[1:])
            row.update(value=0, zero_prefix=prefix)
        elif kind == 'LinkOverride_except_FF':
            expected = ('LD A,(IX+#15)', 'INC A', 'RET Z', 'DEC A', 'LD (IX+#0B),A')
            addresses = (0x662B, 0x662E, 0x662F, 0x6630, 0x6631)
            assert tuple(code[address]['operation'] for address in addresses) == expected
            row.update(source_byte_offset=0x15, accepted_source_range=[0, 254],
                index_range_check_present=False,
                prefix=[code[address] for address in addresses])
        rows.append(row)
    assert len(rows) == 29 and sum(row['LinkedIndex_writer'] for row in rows) == 28
    assert sum(row['value_source'] == 'literal' for row in rows) == 12
    assert {row['PC'] for row in rows if row['value_source'] not in ('literal', 'H')} == set(kinds)
    return dict(indexed_offset_0B_sites=29, record_LinkedIndex_sites=28,
        independent_wide_vector_site=0x6943,
        value_source_counts=dict(sorted(Counter(row['value_source'] for row in rows
            if row['LinkedIndex_writer']).items())), sites=rows,
        domain_00_to_1A_or_FF_preserved_by_all_writers_proved=False,
        indirect_word_block_stack_or_generated_writers_exhausted=False,
        IX_IY_runtime_base_provenance_not_assumed=True)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    functions_bytes = (reports / 'Functions.json').read_bytes()
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    flow, functions, modified = json.loads(flow_bytes), json.loads(functions_bytes), json.loads(modified_bytes)
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    # Контроли различают HALT, индексное чтение, BIT и все классы индексных записей.
    for raw, expected in (('dd7600', None), ('dd7e06', None), ('fdcb0646', None),
                          ('dd360600', ('IX', 6, 2)), ('fd34ff', ('IY', -1, 2)),
                          ('ddcb2706', ('IX', 0x27, 2)), ('fdcb3f86', ('IY', 0x3F, 2)),
                          ('ddfdcb80c6', ('IY', -128, 3))):
        assert destination(bytes.fromhex(raw)) == expected
    sites, checked = [], 0
    for group in flow:
        if group['name'] not in ('Action', 'ActionBoot'):
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            checked += 1
            target = destination(raw)
            textual = re.search(r'\((IX|IY)\+#([0-9A-F]{2})\)', row['operation'])
            textual_store = textual is not None and row['operation'].startswith(
                ('LD (', 'INC (', 'DEC (', 'RLC ', 'RRC ', 'RL ', 'RR ', 'SLA ', 'SRA ', 'SLL ', 'SRL ', 'SET ', 'RES '))
            assert bool(target) == textual_store, row
            if target is None:
                continue
            register, displacement, byte_index = target
            assert textual.group(1) == register and int(textual.group(2), 16) == displacement & 255
            owners = [f for f in functions if f['region'] == group['name'] and f['slot'] == row['slot']
                      and f['offset'] <= row['offset'] < f['end_offset']]
            assert len(owners) == 1
            patches = [dict(writer=r['writer'], path=r['path'], target=r['target'], size=r['size'])
                for r in modified if r.get('target_region', r['region']) == group['name']
                and r['target'] <= row['address'] + byte_index < r['target'] + r['size']]
            sites.append(dict(region=group['name'], PC=row['address'], slot=row['slot'], file_offset=row['offset'],
                hex=row['hex'], operation=row['operation'], source=owners[0]['path'],
                register=register, displacement=displacement, displacement_address=row['address'] + byte_index,
                registered_displacement_writers=patches))
    assert len(sites) == 377 and len({row['source'] for row in sites}) == 59
    assert min(row['displacement'] for row in sites) == 0 and max(row['displacement'] for row in sites) == 0x26
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(), functions_sha256=sha256(functions_bytes).hexdigest(),
        modified_code_sha256=sha256(modified_bytes).hexdigest(), original_instructions_physically_checked=checked,
        indexed_store_count=len(sites), owner_count=59,
        displacement_counts=dict(sorted(Counter(row['displacement'] for row in sites).items())),
        registered_mutable_displacement_site_count=sum(bool(row['registered_displacement_writers']) for row in sites),
        sites=sites, linked_index_value_sources=linked_index_sources(sites, flow),
        raw_and_textual_write_decoders_agree=True, decoder_controls=8,
        original_displacements_27_to_3F_absent=True,
        IX_IY_record_base_provenance_not_assumed=True,
        all_runtime_displacement_or_opcode_writers_exhausted=False,
        other_pointer_block_stack_generated_writers_exhausted=False,
        record_tails_globally_unused_proved=False, model_offset_global_parity_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionIndexedStoreInventoryInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('indexed_store_count', 'owner_count',
        'original_instructions_physically_checked', 'registered_mutable_displacement_site_count')}))
    return result


if __name__ == '__main__':
    inspect()
