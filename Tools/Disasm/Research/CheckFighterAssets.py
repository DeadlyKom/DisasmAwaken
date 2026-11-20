"""Точные связи 36 указателей BAR, 204 записей и 56 маскированных изображений."""
import json

from FighterAssetData import ROOT, original, decode, render, parse


def inspect_unindexed_tail_geometry_sources():
    """Проверенные источники геометрии хвоста BD2, без выбора размера по виду изображения.

    Документация: ../../../Docs/FighterAssets.md#почему-размер-хвоста-bd2-остаётся-открытым
    """
    from hashlib import sha256
    bar,banks=original();_,groups,sprites,ends=decode(bar,banks)
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    entries={row['slot']:row for row in manifest['entries']}
    for slot,data in [(39,bar)]+[(40+i,data) for i,data in enumerate(banks)]:
        entry=entries[slot]
        assert len(data)==entry['length'] and data==disk[entry['offset']:entry['offset']+len(data)]
    entry=entries[39]
    sectors=(ROOT/'Tools/Disasm/Extracted/Active/39_BAR.C.sectors.bin').read_bytes()
    assert sectors==disk[entry['offset']:entry['offset']+entry['allocated_length']]
    start=ends[2];tail=banks[2][start:]
    assert start==0x3CA8 and len(tail)==720

    def descriptors(address,size):
        # Поиск пятибайтового описателя даже вне границ известных записей и логической длины BAR.
        return [i for i in range(len(sectors)-4)
            if sectors[i]==2 and int.from_bytes(sectors[i+1:i+3],'little')==address
            and sectors[i+3]>0 and sectors[i+4]>0 and 2*sectors[i+3]*sectors[i+4]==size]

    assert not descriptors(0xC000+start,len(tail))
    controls=descriptors(0xF888,2*6*88)
    assert controls and (2,0x3888,6,88) in sprites
    # Сопоставление всего хвоста с каждым возможным непрерывным фрагментом четырёх исходных BD.
    matches=[]
    for bank,data in enumerate(banks):
        position=0
        while True:
            found=data.find(tail,position)
            if found<0:break
            matches.append(dict(bank=bank,file_offset=found));position=found+1
    assert matches==[dict(bank=2,file_offset=start)]
    # Перечень размеров одного полного кадра при двух байтах на ячейку и байтовых Width/Height.
    sizes=[dict(width_bytes=w,height_rows=h) for w in range(1,256) for h in range(1,256)
           if 2*w*h==len(tail)]
    assert len(sizes)==22
    equal_size=[dict(bank=bank,file_offset=offset,width_bytes=w,height_rows=h,
                     exact_bytes_equal=banks[bank][offset:offset+720]==tail)
                for bank,offset,w,h in sprites if 2*w*h==720]
    assert equal_size==[dict(bank=0,file_offset=0x2F7A,width_bytes=6,height_rows=60,exact_bytes_equal=False)]
    result=dict(passed=True,original_disk_sha256=manifest['sha256'],BAR_logical_bytes=len(bar),
        BAR_allocated_bytes=len(sectors),checked_pose_groups=len(groups),checked_unique_frames=len(sprites),
        BD2_tail_file_offset=start,BD2_tail_bytes=len(tail),BD2_tail_sha256=sha256(tail).hexdigest(),
        target_descriptor_address=0xFCA8,descriptor_matches_in_BAR_and_sector_tail=[],
        positive_descriptor_control_address=0xF888,positive_descriptor_control_offsets=controls,
        exact_tail_matches_in_logical_BD_files=matches,single_frame_extent_candidates=sizes,
        equal_size_indexed_frames=equal_size,
        candidate_dimensions_are_only_extent_factorizations=True,
        alternate_archives_or_compressed_relocated_matches_excluded=False,
        dimensions_or_game_consumer_proved=False,CPU_execution=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/FighterUnindexedTailGeometryInspection.json').write_text(
        json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result


def inspect_unindexed_tail_whole_disk_descriptors():
    """Пятибайтовый описатель хвоста BD2 во всех физических байтах оригинального TRD.

    Документация: ../../../Docs/FighterAssets.md#поиск-описателя-хвоста-bd2-во-всём-образе
    """
    from hashlib import sha256
    from pathlib import Path
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert len(disk) == manifest['size'] == 655360
    assert sha256(disk).hexdigest() == manifest['sha256']
    parent_bytes = (reports / 'FighterUnindexedTailGeometryInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed'] and parent['original_disk_sha256'] == manifest['sha256']
    bar, banks = original()
    for slot, data in [(39, bar)] + [(40 + index, data) for index, data in enumerate(banks)]:
        entry = next(row for row in manifest['entries'] if row['slot'] == slot)
        assert data == disk[entry['offset']:entry['offset'] + entry['length']]
    _, _, sprites, ends = decode(bar, banks)
    assert ends[2] == 0x3CA8 and len(banks[2]) - ends[2] == 720
    address = 0xC000 + ends[2]

    def occurrences(pattern):
        positions, start = [], 0
        while (position := disk.find(pattern, start)) >= 0:
            positions.append(position)
            start = position + 1
        return positions

    # Проверка всех одно-кадровых разложений длины с ненулевыми байтовыми Width и Height.
    candidates = []
    for width in range(1, 256):
        for height in range(1, 256):
            if 2 * width * height != 720:
                continue
            descriptor = bytes((2, address & 255, address >> 8, width, height))
            candidates.append(dict(width_bytes=width, height=height, descriptor_hex=descriptor.hex(),
                                   disk_offsets=occurrences(descriptor)))
    assert len(candidates) == 22 and all(not row['disk_offsets'] for row in candidates)
    # Положительные контроли используют все 56 кадров, чьи описатели подтверждены BAR.
    controls = []
    for bank, offset, width, height in sprites:
        pointer = 0xC000 + offset
        descriptor = bytes((bank, pointer & 255, pointer >> 8, width, height))
        positions = occurrences(descriptor)
        assert positions
        controls.append(dict(bank=bank, file_offset=offset, width_bytes=width, height=height,
                             descriptor_hex=descriptor.hex(), disk_offsets=positions))
    assert len(controls) == 56
    literal_words = []
    for position in occurrences(address.to_bytes(2, 'little')):
        owners = []
        for entry in manifest['entries']:
            relative = position - entry['offset']
            if 0 <= relative < entry['allocated_length']:
                owners.append(dict(slot=entry['slot'], name=entry['name'], deleted=entry['deleted'],
                                   file_offset=relative, inside_logical_length=relative + 2 <= entry['length']))
        literal_words.append(dict(disk_offset=position, surrounding_hex=disk[max(0, position - 3):position + 7].hex(),
                                  catalogue_allocation_contexts=owners, pointer_use_proved=False))
    assert len(literal_words) == 9
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_geometry_report_sha256=sha256(parent_bytes).hexdigest(),
        physical_disk_bytes_searched=len(disk), includes_deleted_free_service_and_sector_tail_bytes=True,
        target_address=address, tail_file_offset=ends[2], tail_bytes=720,
        single_frame_descriptor_candidates=candidates, positive_known_frame_controls=controls,
        raw_little_endian_address_hits=literal_words,
        absence_scope='exact_uncompressed_five_byte_BAR_descriptor_for_one_complete_720_byte_frame',
        other_descriptor_encodings_or_split_records_excluded=False,
        generated_or_compressed_descriptors_excluded=False, tail_geometry_or_consumer_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'FighterTailWholeDiskDescriptorsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def main():
    bar, banks = original()
    pointers, groups, sprites, ends = decode(bar, banks)
    assert len(pointers) == 36 and len(groups) == 37 and len(sprites) == 56
    assert sum(group['count'] for group in groups) == 204
    assert ends == {0: 16268, 1: 16152, 2: 15528, 3: 12048}
    assert parse(render(bar, pointers, groups))[0] == bar
    result = dict(passed=True, total_cases=204, pointer_count=36, group_count=37, sprite_count=56,
                  bar_logical_bytes=len(bar), sprite_bytes=sum(ends.values()),
                  unreferenced_groups=sorted(set(group['offset'] for group in groups) - set(pointers)),
                  mask_pixel_intersections=0, banks=[dict(bank=bank, covered=ends[bank],
                      logical_length=len(data), unclassified_suffix=len(data) - ends[bank])
                      for bank, data in enumerate(banks)],
                  runtime_consumer_exercised_in_this_check=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/FighterAssetsVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
