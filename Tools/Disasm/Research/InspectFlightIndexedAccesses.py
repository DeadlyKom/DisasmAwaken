"""Все индексные чтения и записи полётных фаз, без предположения о фактической базе IX/IY.

Документация: ../../../Docs/ActionObjectRecords.md#все-индексные-чтения-и-записи-полётных-фаз
"""
from collections import Counter
from hashlib import sha256
import json
import re
from pathlib import Path

from CheckIntro import ROOT
from InspectActionIndexedStoreInventory import destination


def indexed_access(raw):
    cursor, register = 0, None
    while cursor < len(raw) and raw[cursor] in (0xDD, 0xFD):
        register = 'IX' if raw[cursor] == 0xDD else 'IY'
        cursor += 1
    if register is None or cursor + 1 >= len(raw):
        return None
    opcode = raw[cursor]
    if opcode == 0xCB:
        assert cursor + 2 < len(raw)
        mode = 'read' if 0x40 <= raw[cursor + 2] < 0x80 else 'read_write'
    elif opcode in (0x34, 0x35):
        mode = 'read_write'
    elif opcode == 0x36 or 0x70 <= opcode <= 0x77 and opcode != 0x76:
        mode = 'write'
    elif opcode in (0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x7E,
                    0x86, 0x8E, 0x96, 0x9E, 0xA6, 0xAE, 0xB6, 0xBE):
        mode = 'read'
    else:
        return None
    value = raw[cursor + 1]
    return register, value if value < 128 else value - 256, cursor + 1, mode


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    inputs = {name: (reports / name).read_bytes()
              for name in ('ControlFlow.json', 'Functions.json', 'ModifiedCode.json')}
    flow, functions, modified = (json.loads(inputs[name])
                                for name in ('ControlFlow.json', 'Functions.json', 'ModifiedCode.json'))
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    controls = (
        ('dd7e27', ('IX', 39, 2, 'read')), ('fd86ff', ('IY', -1, 2, 'read')),
        ('dd368000', ('IX', -128, 2, 'write')), ('fd343f', ('IY', 63, 2, 'read_write')),
        ('ddcb2746', ('IX', 39, 2, 'read')), ('fdcbff00', ('IY', -1, 2, 'read_write')),
        ('ddfdcb80c6', ('IY', -128, 3, 'read_write')), ('dd7600', None),
        ('dd21ffff', None), ('fd22ffff', None), ('dde3', None), ('edf9', None))
    for encoded, expected in controls:
        assert indexed_access(bytes.fromhex(encoded)) == expected
    sites, checked = [], Counter()
    phases = {'Action', 'ActionBoot', 'Controls', 'ThreeD', 'Voxel'}
    for group in flow:
        if group['name'] not in phases:
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked[group['name']] += 1
            access = indexed_access(raw)
            textual = re.search(r'\((IX|IY)([+-])#([0-9A-F]{2})\)', row['operation'])
            assert bool(access) == bool(textual), row
            if access is None:
                continue
            register, displacement, position, mode = access
            literal = int(textual[3], 16) * (-1 if textual[2] == '-' else 1)
            assert textual[1] == register and literal & 255 == displacement & 255
            store = destination(raw)
            assert bool(store) == (mode in ('write', 'read_write'))
            if store:
                assert store == access[:3]
            owners = [owner for owner in functions if owner['region'] == group['name']
                      and owner['slot'] == row['slot'] and owner['offset'] <= row['offset'] < owner['end_offset']]
            assert len(owners) == 1, row
            patches = [dict(writer=patch['writer'], source=patch['path']) for patch in modified
                       if patch.get('target_region', patch['region']) == group['name']
                       and patch['target'] <= row['address'] + position < patch['target'] + patch['size']]
            sites.append(dict(region=group['name'], PC=row['address'], slot=row['slot'],
                file_offset=row['offset'], hex=row['hex'], operation=row['operation'],
                source=owners[0]['path'], register=register, displacement=displacement, mode=mode,
                displacement_address=row['address'] + position, registered_displacement_writers=patches))
    assert sum(checked.values()) == 25702 and len(sites) == 841
    assert {row['displacement'] for row in sites} == {-1} | set(range(39))
    negative = [row for row in sites if row['displacement'] < 0]
    assert [(row['region'], row['PC'], row['hex']) for row in negative] == [('Action', 0x6F36, 'dda6ff')]
    action = {row['address']: row for group in flow if group['name'] == 'Action'
              for row in group['instructions']}
    assert action[0x6F1D]['operation'] == 'LD IX,#9D4C'
    assert action[0x6F2E]['operation'] == action[0x6F30]['operation'] == 'INC IX'
    assert action[0x6F36]['operation'] == 'AND (IX-#01)'
    masks = list(range(0x9D4D, 0x9D82, 2))
    assert len(masks) == 27 and max(masks) < 0xA100
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        store_decoder_sha256=sha256((Path(__file__).parent / 'InspectActionIndexedStoreInventory.py').read_bytes()).hexdigest(),
        input_report_sha256={name: sha256(raw).hexdigest() for name, raw in inputs.items()},
        checked_instructions_by_phase=dict(checked), indexed_memory_instruction_positions=len(sites),
        counts_by_mode=dict(Counter(row['mode'] for row in sites)),
        counts_by_phase=dict(Counter(row['region'] for row in sites)), decoder_controls=len(controls),
        negative_displacement_sites=negative,displacements_27_to_3F=[],
        negative_site_scan_context=dict(initial_IX=0x9D4C, increments_before_mask_read=2,
            condition_count=27, mask_addresses=masks, does_not_overlap_object_pool=True,
            normal_scan_entry_and_frame_IX_restore_required=True,
            arbitrary_mid_entry_or_corrupted_saved_IX_excluded=False),
        displacement_min=-1,displacement_max=38,
        registered_displacement_writer_sites=sum(bool(row['registered_displacement_writers']) for row in sites),
        sites=sites, shared_physical_code_counted_separately_by_loaded_phase=True,
        raw_opcode_text_and_store_classifier_crosschecked=True,
        all_runtime_IX_IY_bases_are_record_bases_proved=False,
        all_runtime_opcode_and_displacement_writers_exhausted=False,
        other_computed_block_stack_ROM_and_generated_accesses_exhausted=False,
        record_tails_globally_unused_proved=False, CPU_execution=False,
        assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/FlightIndexedAccessesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result[key] for key in ('indexed_memory_instruction_positions',
          'counts_by_mode', 'counts_by_phase', 'registered_displacement_writer_sites')}))
