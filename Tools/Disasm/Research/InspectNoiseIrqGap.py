"""Промежуток FA61..FD00 вне консервативного домена шумового ROM IRQ.

Документация: ../../../Docs/UnclassifiedRanges.md#промежуток-fa61fd00-и-шумовой-irq
"""
from hashlib import sha256
import json
from pathlib import Path
from CheckActionNoiseIrqAddressDomain import check_rom,target_accesses,flat_action,ROM48,ROM128,ROOT,HALT_SP
from InspectRenderHeaderAbsoluteAccesses import absolute_operand


def original_absolute_accesses(disk, manifest):
    """Абсолютные пересечения во всех фазах с отдельной проверкой банкового контекста VOXAL."""
    folder = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (folder/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    entries = {row['slot']: row for row in manifest['entries']}
    watched = set(range(0xFA61, 0xFD01))
    hits = []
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
            operand = absolute_operand(raw)
            if operand is None or operand[0] not in ('read', 'write'):
                continue
            absolute += 1
            mode, address, width = operand
            touched = sorted(watched.intersection((address + index) & 65535 for index in range(width)))
            if touched:
                hits.append(dict(region=group['name'], instruction=row, mode=mode,
                                 touched_addresses=touched))
    assert checked == 50959 and absolute == 4315
    assert [(row['region'], row['instruction']['address'], row['mode']) for row in hits] == [
        ('Voxel', 0xFA4A, 'write'), ('Voxel', 0xFA4D, 'write'), ('Voxel', 0xFA51, 'write')]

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
    for hit, name in zip(hits, ('Horizontal', 'Vertical', 'Depth')):
        hit.update(required_physical_bank=3, physical_gap_bank=0,
                   target='VoxelProjectionState.' + name,
                   gap_written_in_verified_caller_context=False)
    return dict(instructions_physically_checked=checked, absolute_memory_operands_checked=absolute,
                control_flow_sha256=sha256(flow_bytes).hexdigest(), numeric_overlaps=hits,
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
    direct = original_absolute_accesses(original, manifest)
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
