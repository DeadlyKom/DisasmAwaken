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
        sites=sites, raw_and_textual_write_decoders_agree=True, decoder_controls=8,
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
