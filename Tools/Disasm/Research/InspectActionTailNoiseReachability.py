"""Условные чтения промежутков ACTION при шумовом IRQ и исходных нулевых флагах.

Документация: ../../../Docs/ActionNoiseExit.md#условные-чтения-нулевых-промежутков
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckIntro import ROOT
from CheckActionNoiseExit import ROM48, ROM128, flat_action
from CheckActionNoiseIrqAddressDomain import check_rom, target_accesses, walk_irq


def flag_invariant(path, action, extended):
    profile = check_rom(path, action, extended=extended)
    instructions, _, _ = walk_irq(Path(path).read_bytes())
    expected = {0x0045:'INC (IY+#40)', 0x02FF:'LD D,(IY+#01)',
                0x0302:'PUSH HL', 0x0303:'CALL #0333', 0x030B:'SET 5,(IY+#01)',
                0x0333:'LD A,E', 0x0334:'CP #3A', 0x0336:'JR C,#0367',
                0x0338:'DEC C', 0x0339:'JP M,#034F', 0x034F:'LD HL,#0229',
                0x0352:'BIT 0,B', 0x0354:'JR Z,#034A',
                0x0356:'BIT 3,D', 0x0358:'JR Z,#0364', 0x035A:'BIT 3,(IY+#30)'}
    assert all(instructions[pc].operation==operation for pc,operation in expected.items())
    # Проверка отсутствия входов в середину короткого пути, сохраняющего D от загрузки флага.
    allowed={pc:set() for pc in (0x0302,0x0303,0x0333,0x0334,0x0336,0x0338,0x0339,
                                0x034F,0x0352,0x0354,0x0356,0x0358,0x035A)}
    allowed[0x0333]={0x0303}
    allowed[0x034F]={0x0339}
    incoming={pc:set() for pc in allowed}
    for pc,instruction in instructions.items():
        match=re.fullmatch(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})',instruction.operation)
        if match and int(match[1],16) in incoming:
            incoming[int(match[1],16)].add(pc)
    assert incoming==allowed
    assert instructions[0x0332].operation=='RET'
    indexed = {row['pc']:row for row in profile['iy_accesses']}
    increment = set(indexed[0x0045]['effective_addresses'])
    set5 = set(indexed[0x030B]['effective_addresses'])
    flags = profile['letter_flag_and_target_candidates']
    assert {flag for flag,_ in flags}.intersection(increment)=={0xFD7C}
    # SET 5 сохраняет проверяемый бит 3 при любом входном значении.
    assert all((value & 8)==((value | 32) & 8) for value in range(256))
    rows = []
    for flag,target in flags:
        accesses = target_accesses(profile,flag)
        assert action[flag]==0
        assert not accesses['other_indirect_pcs'] and not accesses['absolute_pcs']
        assert not accesses['stack_access_possible']
        assert flag in set5
        rows.append(dict(flag_address=flag,target_address=target,initial_flag=0,
                         bit3_can_be_set_by_ROM_increment=flag in increment,
                         SET5_preserves_bit3=True,
                         target_read_excluded_from_zero_flag=flag not in increment))
    assert [(row['flag_address'],row['target_address']) for row in rows
            if row['bit3_can_be_set_by_ROM_increment']]==[(0xFD7C,0xFDAB)]
    return profile,dict(rom_sha256=profile['sha256'],flags=rows,
                       only_exception_flag=0xFD7C,only_exception_target=0xFDAB,
                       verified_noise_IRQ_frame_required=True,
                       no_external_flag_writes_required=True,
                       prefix_LDIR_destination=[0x8000,0x8C00])


def inspect_tail_partition():
    """Полное физическое покрытие хвоста, файловые смещения не смешиваются с CPU-адресами."""
    reports = ROOT / 'Tools/Disasm/Reports'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    map_bytes = (reports / 'SourceMap.json').read_bytes()
    rows = sorted((row for row in json.loads(map_bytes)
                   if row['slot'] == 17 and row['offset'] >= 0x9866), key=lambda row: row['offset'])
    cursor, groups, parts = 0x9866, {}, []
    for row in rows:
        assert row['offset'] == cursor and row['length'] > 0
        raw = disk[entry['offset'] + cursor:entry['offset'] + cursor + row['length']]
        assert raw == bytes(row['length'])
        source = (ROOT / row['path']).read_bytes()
        if row['kind'] == 'unclassified':
            group = 'unresolved_zero_gaps'
        elif 'InitialNoiseIrqByte' in row['path']:
            group = 'conditional_ROM_cells'
        elif row['path'].endswith('/PolygonScratch.asm'):
            group = 'polygon_scratch'
        else:
            assert row['path'].endswith('/UnusedFinalTail.bin')
            group = 'final_tail'
        if row['kind'] == 'typed_data':
            assert group == 'polygon_scratch' and row['length'] == 2
            literals = [int(match[1], 16) for line in source.decode('utf-8').splitlines()
                        if (match := re.fullmatch(r'\s*#([0-9A-F]{2}),?\s*', line.split(';', 1)[0]))]
            assert bytes(literals) == raw
        else:
            assert source == raw
        count = groups.setdefault(group, dict(ranges=0, bytes=0))
        count['ranges'] += 1
        count['bytes'] += row['length']
        parts.append(dict(path=row['path'], file_offset=cursor, length=row['length'],
                          CPU_start=0x6000 + cursor, CPU_end_exclusive=0x6000 + cursor + row['length'],
                          physical_bank=0, group=group, source_sha256=sha256(source).hexdigest()))
        cursor += row['length']
    assert cursor == 0xA000 and sum(row['bytes'] for row in groups.values()) == 1946
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_map_sha256=sha256(map_bytes).hexdigest(), groups=groups, parts=parts,
        file_offsets=[0x9866, 0xA000], CPU_addresses=[0xF866, 0x10000], physical_bank=0,
        all_original_tail_bytes_zero=True, all_resource_bytes_or_literals_matched=True,
        include_placement_or_assembly_proved=False, runtime_accesses_rechecked=False,
        unresolved_gap_roles_proved=False, whole_game_unusedness_proved=False, assembly_executed=False)
    (reports / 'ActionTailPhysicalPartitionInspection.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(groups, indent=2))
    return report


def main():
    reports = ROOT/'Tools/Disasm/Reports'
    source_map_bytes=(reports/'SourceMap.json').read_bytes()
    source_map=json.loads(source_map_bytes)
    action=flat_action()
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==17)
    assert bytes(action[0xF866:])==disk[entry['offset']+0x9866:entry['offset']+0xA000]
    # Шумовой префикс копирует 0C00 байтов по 8000, с нулевыми флагами хвоста он не пересекается.
    assert bytes(action[0x606C:0x607D])==bytes.fromhex('C5 11 00 80 ED 5F 6F 26 05 01 00 0C ED B0 FB 76 F3')
    profiles=[flag_invariant(path,action,extended) for path,extended in ((ROM48,False),(ROM128[1],True))]
    ranges=[]
    for resource in source_map:
        if resource['slot']!=17 or resource['kind']!='unclassified' or resource['offset']<0x9866:
            continue
        raw=(ROOT/resource['path']).read_bytes()
        assert raw==bytes(action[0x6000+resource['offset']:0x6000+resource['offset']+resource['length']])
        assert sha256(raw).hexdigest()==resource['sha256']
        candidates=[]
        for address in range(0x6000+resource['offset'],0x6000+resource['offset']+resource['length']):
            for profile,invariant in profiles:
                access=target_accesses(profile,address)
                if not access['access_possible']:
                    continue
                assert access['indexed_pcs']==[0x035A]
                assert not access['other_indirect_pcs'] and not access['absolute_pcs']
                assert not access['stack_access_possible']
                flag=next(row for row in invariant['flags'] if row['target_address']==address)
                assert flag['target_read_excluded_from_zero_flag']
                candidates.append(dict(address=address,ROM=profile['sha256'],read_pc=0x035A,
                                       zero_flag_address=flag['flag_address']))
        ranges.append(dict(path=resource['path'],offset=resource['offset'],length=len(raw),
                           conservative_candidates=candidates,
                           accesses_under_verified_flag_invariant=0))
    result=dict(passed=True,original_disk_sha256=manifest['sha256'],
                source_map_sha256=sha256(source_map_bytes).hexdigest(),
                ranges=ranges,range_count=len(ranges),bytes_checked=sum(row['length'] for row in ranges),
                conservative_distinct_candidate_addresses=sorted({hit['address'] for row in ranges
                    for hit in row['conservative_candidates']}),
                ROM_invariants=[invariant for _,invariant in profiles],
                game_writers_before_noise_exhausted=False,arbitrary_initial_flag_states_proved=False,
                whole_game_unusedness_proved=False,source_map_changed=False,
                assembly_executed=False,native_execution=False)
    (reports/'ActionTailNoiseReachabilityInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Сверен',len(ranges),'промежуток ACTION, условные чтения исключены только при заданном инварианте флагов.')


if __name__=='__main__':
    main()
