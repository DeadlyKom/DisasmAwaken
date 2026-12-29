"""Промежуток FA61..FD00 вне консервативного домена шумового ROM IRQ.

Документация: ../../../Docs/UnclassifiedRanges.md#промежуток-fa61fd00-и-шумовой-irq
"""
from hashlib import sha256
import json
from pathlib import Path
import re
from CheckActionNoiseIrqAddressDomain import check_rom,target_accesses,flat_action,ROM48,ROM128,ROOT,HALT_SP
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from InspectVoxelSpriteRowEntries import inspect as inspect_voxel_row_entries


def original_absolute_accesses(disk, manifest, mapping):
    """Абсолютные пересечения во всех фазах с отдельной проверкой банкового контекста VOXAL."""
    folder = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (folder/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    entries = {row['slot']: row for row in manifest['entries']}
    watched = {offset + 0x6000: row['path'] for row in mapping
               if row['slot'] == 17 and row['kind'] == 'unclassified' and row['offset'] >= 0x9866
               for offset in range(row['offset'], row['offset'] + row['length'])}
    hits = []
    index_loads = 0
    index_hits = []
    valid_index_bases = {(address - displacement) & 0xFFFF
                         for address in watched for displacement in range(-128, 128)}
    assert 0xFDE5 in valid_index_bases and 0xFEE4 in valid_index_bases
    assert all((0xFE64 - displacement) & 0xFFFF in valid_index_bases
               for displacement in range(-128, 128))
    checked = absolute = 0
    regions = {}
    # Проверка исходных машинных байтов всех фаз, слово учитывается обоими байтами с оборачиванием адреса.
    for group in flow:
        regions[group['name']] = {row['address']: row for row in group['instructions']}
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            position = entries[row['slot']]['offset'] + row['offset']
            assert disk[position:position + len(raw)] == raw
            checked += 1
            if len(raw) == 4 and raw[0] in (0xDD, 0xFD) and raw[1] == 0x21:
                base = int.from_bytes(raw[2:], 'little')
                register = 'IX' if raw[0] == 0xDD else 'IY'
                assert row['operation'] == f'LD {register},#{base:04X}'
                index_loads += 1
                if base in valid_index_bases:
                    offsets = [d for d in range(-128, 128) if (base + d) & 0xFFFF in watched]
                    index_hits.append(dict(region=group['name'], instruction=row, base=base,
                                           possible_signed_offsets=offsets))
            operand = absolute_operand(raw)
            if operand is None or operand[0] not in ('read', 'write'):
                continue
            absolute += 1
            mode, address, width = operand
            touched = sorted(watched.keys() & {(address + index) & 65535 for index in range(width)})
            if touched:
                hits.append(dict(region=group['name'], instruction=row, mode=mode,
                                 touched_addresses=touched))
    assert checked == 50959 and absolute == 4315
    assert index_loads == 95
    # Наименьший адрес при нулевой базе и знаковом смещении равен #FF80.
    # После отделения двух участков DEC (HL) ни одна из девяти нулевых баз не достаёт до #FF7F.
    assert not index_hits and max(watched) == 0xFF7F
    conditional = {offset + 0x6000 for row in mapping
                   if row['slot'] == 17 and row.get('format') == 'INITIAL_ACTION_VERTEX_DECREMENT'
                   for offset in range(row['offset'], row['offset'] + row['length'])}
    assert conditional == set(range(0xFF80, 0x10000)) - {0xFFDE, 0xFFDF}
    vertex_bases = [(name, pc) for name, code in regions.items() for pc, row in code.items()
                    if row['hex'].lower() in ('dd210000', 'fd210000')]
    assert vertex_bases == [
        ('Station', 0x9A8B), ('Map', 0xDB8A), ('Music', 0xDFE6), ('Action', 0xAFEF),
        ('Action', 0xC71B), ('Action', 0xE794), ('ThreeD', 0xC71B), ('Controls', 0xD23E),
        ('D3D', 0xE890)]
    assert {d & 0xFFFF for d in range(-128, 0) if d not in (-34, -33)} == conditional
    owners = {
        0xEDD3: 'VoxelSpriteState.SavedSP', 0xEDD7: 'VoxelSpriteState.SourceStride',
        0xEE13: 'VoxelSpriteState.RowStepHigh', 0xEE27: 'VoxelSpriteState.RightMaskFull',
        0xEE2A: 'VoxelSpriteState.RightMaskOnly', 0xEE47: 'VoxelSpriteState.FirstPair',
        0xEE67: 'VoxelSpriteState.RowHalfOp', 0xEE6B: 'VoxelSpriteState.PalettePage',
        0xFA3E: 'VoxelProjectionState.VerticalSkip', 0xFA41: 'VoxelProjectionState.HorizontalSkip',
        0xFA4A: 'VoxelProjectionState.Horizontal', 0xFA4D: 'VoxelProjectionState.Vertical',
        0xFA51: 'VoxelProjectionState.Depth',
    }
    assert len(watched) == 1777
    assert [(row['region'], row['instruction']['address'], row['mode']) for row in hits] == [
        ('Voxel', pc, 'write') for pc in owners]

    def sequence(region, pc, expected):
        rows = []
        for operation in expected:
            row = regions[region][pc]
            assert row['operation'] == operation
            rows.append(row)
            pc += len(bytes.fromhex(row['hex']))
        return rows

    # Проверка выбора банка 3 непосредственно перед исходным CALL FA3A.
    caller = sequence('Action', 0x6E16, ['LD A,#13', 'CALL #AB1B', "EX AF,AF'",
                      'PUSH IX', 'CALL #FA3A'])
    selector = sequence('Action', 0xAB1B, ['PUSH BC', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET'])
    # Проверка непрерывного префикса до всех трёх записей, новых вызовов или переключений внутри него нет.
    prefix = sequence('Voxel', 0xFA3A, ['SUB #06', 'NEG', 'LD (#F9FA),A', 'LD (#FA1D),A',
                      'LD A,C', 'LD C,E', 'LD E,A', 'LD A,B', 'LD B,D', 'LD D,A',
                      'LD (#FA67),HL', 'LD (#FA6D),BC', 'LD (#FA6A),DE'])
    assert all(row['slot'] == 21 for row in prefix)
    assert 0x13 & 7 == 3 and not 0x13 & 0x20
    # Внутри Voxel внешние CALL ведут только в фиксированный делитель ACTION.
    # Исходный JP #0000 получает допустимый адрес развёрнутой строки в том же банке.
    voxel = regions['Voxel']
    divider = {pc: row for pc, row in regions['Action'].items() if 0xAE73 <= pc <= 0xAF42}
    assert len(voxel) == 3451 and {row['slot'] for row in voxel.values()} == {20, 21}
    assert len(divider) == 138 and divider[0xAF42]['operation'] == 'RET'
    assert all(hit['instruction']['slot'] == 21 for hit in hits)
    flow_pattern = re.compile(r'(?:CALL|JP|JR|DJNZ) (?:[A-Z]+,)?#([0-9A-F]{4})')
    for code in (voxel, divider):
        assert all(not row['operation'].startswith(('OUT', 'OTIR', 'OTDR', 'EI', 'RST', 'JP ('))
                   for row in code.values())
    external = {pc: int(match[1], 16) for pc, row in voxel.items()
                if (match := flow_pattern.fullmatch(row['operation'])) and int(match[1], 16) not in voxel}
    assert external == {0xEE77: 0, 0xFA06: 0xAE73, 0xFA28: 0xAE73}
    assert all(int(match[1], 16) in divider for row in divider.values()
               if (match := flow_pattern.fullmatch(row['operation'])))
    assert all(not row['operation'].startswith('CALL') for row in divider.values())
    row_entries = inspect_voxel_row_entries()
    assert row_entries['dynamic_targets'] == 64
    assert all(row[field] in voxel for row in row_entries['targets'] for field in ('even_entry', 'odd_entry'))
    variables = (ROOT / 'Includes/Variables/Include.inc').read_text('utf-8-sig')
    for hit in hits:
        name = owners[hit['instruction']['address']]
        module, symbol = name.split('.')
        block = re.search(r'^\s*module ' + module + r'\s*$(.*?)^\s*endmodule\b', variables, re.M | re.S)[1]
        assert re.search(r'^' + symbol + r'\s+equ #' + f"{hit['touched_addresses'][0]:04X}" + r'\b', block, re.M)
        hit.update(required_physical_bank=3, physical_gap_bank=0,
                   target=name, numeric_alias_resources=sorted({watched[a] for a in hit['touched_addresses']}),
                   gap_written_in_verified_caller_context=False)
    return dict(instructions_physically_checked=checked, absolute_memory_operands_checked=absolute,
                control_flow_sha256=sha256(flow_bytes).hexdigest(),
                numeric_overlaps=[hit for hit in hits if hit['instruction']['address'] >= 0xFA4A],
                all_unclassified_ACTION_bytes_checked=len(watched), all_ACTION_tail_numeric_overlaps=hits,
                immediate_index_loads_checked=index_loads, numeric_signed_index_base_candidates=index_hits,
                signed_index_base_domain_count=len(valid_index_bases),
                zero_base_loads_at_boundary=vertex_bases,
                voxel_phase_physical_instruction_count=len(voxel), fixed_divider_instruction_count=len(divider),
                external_VOXAL_control_targets=external, verified_in_bank_row_entry_targets=row_entries['dynamic_targets'],
                original_bank_selecting_caller=caller, original_selector=selector,
                original_projection_prefix=prefix, word_predecessor_and_16bit_wrap_checked=True,
                absolute_decoder_source_sha256=sha256((Path(__file__).parent/'InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
                assumptions=['original ResumeVisualEffect path, paging unlocked, valid fixed-RAM stack',
                             'original VOXAL opcodes in bank 3, no IRQ NMI or external paging change'],
                all_computed_block_stack_generated_or_unregistered_accesses_excluded=False)


def inspect():
    reports=ROOT/'Tools/Disasm/Reports'
    source_map=reports/'SourceMap.json';mapping=json.loads(source_map.read_bytes())
    rows=[r for r in mapping if r['slot']==17 and r['offset']==0x9A61]
    assert len(rows)==1;resource=rows[0]
    assert resource['kind']=='unclassified' and resource['length']==672
    original=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(original).hexdigest()==manifest['sha256']
    entry=next(e for e in manifest['entries'] if e['slot']==17)
    data=(ROOT/resource['path']).read_bytes();offset=entry['offset']+resource['offset']
    assert sha256(data).hexdigest()==resource['sha256'] and data==original[offset:offset+672]
    direct = original_absolute_accesses(original, manifest, mapping)
    action=flat_action();assert bytes(action[0xFA61:0xFD01])==data
    profiles=[]
    # Проверка каждого байта всеми формами адресации, отсутствие прямой ссылки не подменяет её.
    for path,extended in ((ROM48,False),(ROM128[1],True)):
        profile=check_rom(path,action,extended=extended)
        hits=[target_accesses(profile,address) for address in range(0xFA61,0xFD01)
              if target_accesses(profile,address)['access_possible']]
        assert not hits
        left=target_accesses(profile,0xFA60);right=target_accesses(profile,0xFD01)
        assert left['access_possible'] and right['access_possible']
        profiles.append(dict(ROM=profile['rom'],ROM_sha256=profile['sha256'],
            graph_instructions=profile['instructions'],control_states=profile['control_states'],
            checked_bytes=672,possible_accesses=hits,left_control=left,right_control=right,
            stack_range_end_exclusive=[profile['stack_bottom'],HALT_SP],
            all_256_noise_copy_R_values_and_initial_system_IY=True,
            indexed_other_indirect_absolute_word_and_stack_checked=True,
            original_noise_HALT_stack_and_no_nested_IRQ_required=True))
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        IRQ_domain_source_sha256=sha256((Path(__file__).parent/'CheckActionNoiseIrqAddressDomain.py').read_bytes()).hexdigest(),
        source_map_sha256=sha256(source_map.read_bytes()).hexdigest(),source_resource=resource,
        CPU_range_end_exclusive=[0xFA61,0xFD01],file_offset_range_end_exclusive=[0x9A61,0x9D01],
        intended_upper_bank=0,profiles=profiles,resource_still_unclassified=True,
        original_absolute_access_inspection=direct,
        other_game_consumers_and_writers_or_global_unusedness_proved=False,
        CPU_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/NoiseIrqGapInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=r['passed'],bytes=672,ROM_profiles=len(r['profiles']),possible_accesses=0)))
