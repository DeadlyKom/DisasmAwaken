"""Физические суффиксы небейсиковых файлов, длина каталога не используется как доказательство неиспользуемости."""
import hashlib,json
from CheckIntro import ROOT


def inspect_datas_source_suffix(image, entry, tail):
    """Сопоставляет обе части секторного хвоста DATAS с BRAINPRO."""
    from zipfile import ZipFile

    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSources.zip'
    with ZipFile(archive_path) as archive:
        archived_disk = archive.read('awk1.trd')
    slot = 46
    header = archived_disk[slot * 16:(slot + 1) * 16]
    assert header[:9] == b'BRAINPROa'
    base = (header[15] * 16 + header[14]) * 256
    logical_length = int.from_bytes(header[11:13], 'little')
    assert logical_length == 0x42FD and header[13] * 256 == 0x4300
    source = archived_disk[base:base + logical_length]
    assert entry['name'] == 'DATAS' and entry['length'] == 0x1C2D
    assert entry['allocated_length'] == 0x1D00 and len(tail) == 211
    suffix_offset = entry['offset'] + entry['length']
    assert image[suffix_offset:suffix_offset + len(tail)] == tail

    first = 0x4260
    second = 0x4285
    split = logical_length - first
    assert split == 157 and tail[:split] == source[first:]
    assert tail[split] == archived_disk[base + logical_length] == 0
    assert tail[split + 1:] == source[second:second + 53] == tail[37:90]
    assert archived_disk[base + first:base + first + len(tail)] != tail
    return dict(archive=archive_path.relative_to(ROOT).as_posix(), member='awk1.trd',
                source='BRAINPRO', source_slot=slot, source_disk_offset=base,
                source_logical_length=logical_length, datas_suffix_disk_offset=suffix_offset,
                fragments=[dict(tail_offset=0, source_offset=first, bytes=157),
                           dict(tail_offset=158, source_offset=second, bytes=53)],
                zero_at_tail_offset=split, zero_in_archived_sector_padding=True,
                last_fragment_repeats_tail_offset=37, copy_history_proved=False)


def inspect_threed_zero_suffix(image, entry, current):
    """Сравнивает всё выделение 3DPART с машинным файлом из awk1.trd."""
    from zipfile import ZipFile

    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSources.zip'
    with ZipFile(archive_path) as archive:
        archived_disk = archive.read('awk1.trd')
    slot = 57
    header = archived_disk[slot * 16:(slot + 1) * 16]
    assert header[:9] == b'3DPART  C'
    assert int.from_bytes(header[9:11], 'little') == entry['parameter'] == 0xC000
    length = int.from_bytes(header[11:13], 'little')
    allocated = header[13] * 256
    assert length == entry['length'] == 0x2020 and allocated == entry['allocated_length'] == 0x2100
    base = (header[15] * 16 + header[14]) * 256
    archived = archived_disk[base:base + allocated]
    assert len(current) == allocated and image[entry['offset']:entry['offset'] + allocated] == current
    assert current[length:] == archived[length:] == bytes(224)
    assert current[length - 1] == archived[length - 1] == 0xFE
    assert image[entry['offset'] + allocated] != 0 and archived_disk[base + allocated] != 0
    differences = [offset for offset, pair in enumerate(zip(archived, current, strict=True))
                   if pair[0] != pair[1]]
    assert differences == [0x15CE, 0x15CF, 0x15D2]
    operands = []
    for offset, opcode, before, after in ((0x15CD, 0xCD, 0xABC9, 0xAAE2),
                                          (0x15D0, 0x21, 0xA01D, 0x9F1D)):
        assert archived[offset] == current[offset] == opcode
        assert int.from_bytes(archived[offset + 1:offset + 3], 'little') == before
        assert int.from_bytes(current[offset + 1:offset + 3], 'little') == after
        operands.append(dict(file_instruction_offset=offset, opcode=opcode,
                             archived_word=before, current_word=after))
    return dict(archive=archive_path.relative_to(ROOT).as_posix(), member='awk1.trd', slot=slot,
                archive_disk_offset=base, original_disk_offset=entry['offset'],
                zero_suffix_offset=length, zero_suffix_bytes=allocated - length,
                complete_last_sector_identical=True, allocation_differences=differences,
                changed_operands=operands, zero_padding_origin_proved=False)


def inspect_threed_copy_ancestor(image, action_entry):
    """Различает текст awk1, машинный SP из awk5 и текущий копировщик."""
    from zipfile import ZipFile
    from CheckControlsArchivedHyperEffect import read_entry

    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSources.zip'
    with ZipFile(archive_path) as archive:
        awk1 = archive.read('awk1.trd')
        awk5 = archive.read('awk5.trd')
    overlay_origin, overlay, _ = read_entry(awk1, b'3DPART  C')
    old_origin, old, _ = read_entry(awk5, b'SP      C')
    assert overlay_origin == 0xC000 and old_origin == action_entry['parameter'] == 0x6000
    base = action_entry['offset']
    current = image[base:base + action_entry['length']]
    old_code = old[0x4BC6:0x4BFF]
    new_code = current[0x4AE2:0x4B1B]
    assert len(old_code) == len(new_code) == 57
    changed = [offset for offset, pair in enumerate(zip(old_code, new_code, strict=True))
               if pair[0] != pair[1]]
    assert changed == [1, 9, 12, 13, 31, 32, 47, 54]
    assert old_code[:2] == b'\x26\x9F' and new_code[:2] == b'\x26\x9E'
    operands = []
    for offset, opcode, before, after in ((8, 0xCD, 0xABFF, 0xAB1B),
                                          (11, 0x11, 0xA000, 0x9F1C),
                                          (30, 0xC3, 0xABD8, 0xAAF4),
                                          (46, 0xC3, 0xABE9, 0xAB05),
                                          (53, 0xCD, 0xABFF, 0xAB1B)):
        assert old_code[offset] == new_code[offset] == opcode
        assert int.from_bytes(old_code[offset + 1:offset + 3], 'little') == before
        assert int.from_bytes(new_code[offset + 1:offset + 3], 'little') == after
        operands.append(dict(offset=offset, opcode=opcode, old_word=before, current_word=after))
    selector = bytes.fromhex('C5 01 FD 7F ED 79 C1 C9')
    assert old[0x4BFF:0x4C07] == current[0x4B1B:0x4B23] == selector
    assert old[0x75CB:0x75D5] == bytes.fromhex('3A 8D 9B 6F CD C6 AB 21 01 A0')
    assert overlay[0x15C9:0x15D3] == bytes.fromhex('3A 8E 9B 6F CD C9 AB 21 1D A0')
    assert current[0x75C9:0x75D3] == bytes.fromhex('3A 8E 9B 6F CD E2 AA 21 1D 9F')

    _, render, _ = read_entry(awk1, b'3D-II   a')
    _, body, _ = read_entry(awk1, b'BODY    a')
    _, labels, _ = read_entry(awk1, b'LABELS  a')
    _, tables, _ = read_entry(awk1, b'3DTABS  a')
    assert render.split(b'\r')[627:629] == [b'\x06\x8c\x054 REMOVEOBJ',
                                            b'\x06\x8c\x05 \x06\x83\x03\x8c,OBJBUF+1']
    assert body.split(b'\r')[380] == b'REMOVEOBJ'
    assert body.split(b'\r')[386] == b'\x06\x8c\x05 \x06\x83\x03\x8b,OBJBUF'
    assert tables.split(b'\r')[739] == b'OBJBUF:\x06\x85\x05i\x06\x83#100'
    label = labels.split(b'\r')[165]
    assert label.startswith(b'OBJBUF\x06\x89\x04f') and int(label.split(b'f')[-1]) == 0xA01C
    return dict(archive=archive_path.relative_to(ROOT).as_posix(),
                awk1_overlay_call=0xABC9, awk1_overlay_buffer=0xA01C,
                awk1_renderer_source_lines=[628,629], awk1_body_source_lines=[381,387],
                awk1_buffer_source_line=740, awk1_buffer_label_line=166,
                awk5_copy_entry=0xABC6, current_copy_entry=0xAAE2,
                copy_bytes=57, changed_byte_offsets=changed, changed_word_operands=operands,
                old_pointer_page=0x9F, current_pointer_page=0x9E, selector_bytes=selector.hex(),
                awk1_copy_machine_body_verified=False)


def inspect_final_fill_suffix(image, entry, current):
    """Сверяет границу FINALF и самостоятельные повторы байта A3."""
    import re
    from zipfile import ZipFile
    from CheckMissionOfferArchivePresence import iter_packed_streams

    logical = entry['length']
    allocated = entry['allocated_length']
    base = entry['offset']
    assert entry['name'] == 'FINALF' and (logical, allocated) == (0x4AAA, 0x4B00)
    assert current == image[base:base + allocated]
    run_start = logical - 1
    assert current[run_start:] == b'\xA3' * 87 and current[run_start - 1] != 0xA3
    assert image[base + allocated] != 0xA3

    def runs(data):
        return [(match.start(), len(match[0])) for match in re.finditer(rb'\xA3{86,}', data)]

    assert runs(image) == [(base + run_start, 87)]
    matches = [dict(member='original.trd', run_offset=base + run_start, run_bytes=87)]
    images = 1
    decoded = 0
    for _, _, stream in iter_packed_streams(image):
        assert not runs(stream)
        decoded += 1
    archive_dir = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    for path in sorted(archive_dir.glob('*.zip')):
        with ZipFile(path) as archive:
            for member in archive.namelist():
                if not member.lower().endswith(('.trd', '.scl')):
                    continue
                images += 1
                data = archive.read(member)
                for _, _, stream in iter_packed_streams(data):
                    assert not runs(stream)
                    decoded += 1
                found = runs(data)
                if member != 'AWAK_SDC.SCL':
                    assert not found
                    continue
                assert data[:8] == b'SINCLAIR'
                assert int.from_bytes(data[-4:], 'little') == sum(data[:-4])
                cursor = 9 + data[8] * 14
                for slot in range(data[8]):
                    header = data[9 + slot * 14:23 + slot * 14]
                    sector_bytes = header[13] * 256
                    if header[:9] == b'FINALF  C':
                        assert int.from_bytes(header[11:13], 'little') == logical
                        assert sector_bytes == allocated and data[cursor:cursor + sector_bytes] == current
                        assert found == [(cursor + run_start, 87)]
                        matches.append(dict(archive=path.name, member=member, slot=slot,
                                            run_offset=cursor + run_start, run_bytes=87))
                    cursor += sector_bytes
                assert cursor == len(data) - 4
    assert len(matches) == 2 and (images, decoded) == (12, 144)
    return dict(images=images, decoded_streams=decoded, run_file_offset=run_start,
                logical_run_bytes=1, suffix_run_bytes=86, matches=matches,
                original_purpose_proved=False)


def inspect_shared_catalogue_suffixes(image, entries, tail):
    """Связывает остатки одного каталога с секторами пяти файлов и ENGINE."""
    from zipfile import ZipFile
    from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE
    from CheckMissionOfferArchivePresence import find_all, iter_packed_streams

    keys = [tail[offset:offset + 9].lower() for offset in range(12, 252, 16)]

    def scan(data):
        data = data.lower()
        hits = {}
        for index, key in enumerate(keys[:-2]):
            for offset in find_all(data, key):
                for stride in (14, 16):
                    if all(data[offset + jump * stride:offset + jump * stride + 9] == keys[index + jump]
                           for jump in (1, 2)):
                        base = offset - (index + 1) * stride
                        hits.setdefault((base, stride), []).append(index)
        return hits

    sectors = []
    for slot in (39, 40, 41, 42, 43):
        entry = entries[slot]
        file_offset = entry['allocated_length'] - 256
        sectors.append((entry['name'], entry['offset'] + file_offset, entry['length'] - file_offset))
    sectors.append(('ENGINE', DISK_OFFSET + PHYSICAL_SIZE - 256, 0x5B))
    assert [position for _, _, position in sectors] == [4, 0x8C, 0x18, 0x78, 0x10, 0x5B]
    records = []
    for name, base, first in sectors:
        assert image[base + first:base + 256] == tail[first - 4:]
        last_difference = max((index for index in range(4, first)
                               if image[base + index] != tail[index - 4]), default=3)
        records.append(dict(file=name, original_sector_offset=base, catalogue_suffix_offset=first,
                            equal_suffix_starts_at=last_difference + 1, shared_catalogue_bytes=256 - first))
    direct = scan(image)
    assert set(direct) == {(base, 16) for _, base, _ in sectors}

    images = 0
    original_streams = list(iter_packed_streams(image))
    assert all(not scan(stream) for _, _, stream in original_streams)
    decoded = len(original_streams)
    archive_dir = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    for path in sorted(archive_dir.glob('*.zip')):
        with ZipFile(path) as archive:
            for member in archive.namelist():
                if not member.lower().endswith(('.trd', '.scl')):
                    continue
                images += 1
                data = archive.read(member)
                hits = scan(data)
                for _, _, stream in iter_packed_streams(data):
                    assert not scan(stream)
                    decoded += 1
                if member != 'MKDEMO2.SCL':
                    assert not hits, member
                    continue
                assert data[:8] == b'SINCLAIR' and len(hits) == len(sectors)
                assert int.from_bytes(data[-4:], 'little') == sum(data[:-4])
                cursor = 9 + 14 * data[8]
                for slot in range(data[8]):
                    header = data[9 + slot * 14:23 + slot * 14]
                    first = int.from_bytes(header[11:13], 'little')
                    size = header[13] * 256
                    final = cursor + size - 256
                    cursor += size
                    if (final, 16) not in hits:
                        continue
                    name = header[:8].decode('ascii').rstrip()
                    row = next(row for row in records if row['file'] == name)
                    assert first - size + 256 == row['catalogue_suffix_offset']
                    base = row['original_sector_offset']
                    assert data[final:final + 256] == image[base:base + 256]
                    assert hits[final, 16] == direct[base, 16]
                    row.update(published_slot=slot, published_sector_offset=final)
                assert cursor == len(data) - 4
    assert (images, decoded) == (11, 144) and all('published_slot' in row for row in records)
    return dict(images=images + 1, decoded_streams=decoded, sectors=records,
                allocated_bytes=sum(row['shared_catalogue_bytes'] for row in records[:5]),
                directory_disk_identified=False)


def inspect_BAR_directory_fragment():
    """Записи каталога в секторном остатке BAR, без назначения им адресов RAM.

    Документация: ../../../Docs/AllocatedSectorSuffixes.md#фрагмент-каталога-tr-dos-в-хвосте-bar
    """
    from VerifySources import structure_symbols
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    image=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(image).hexdigest()==manifest['sha256']=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    entry=next(row for row in manifest['entries'] if row['slot']==39)
    path='Source/Resources/39_BAR/SectorTail.bin'
    tail=(ROOT/path).read_bytes()
    assert entry['length']==0xC04 and entry['allocated_length']==0xD00 and len(tail)==252
    assert tail==image[entry['offset']+0xC04:entry['offset']+0xD00]
    symbols=structure_symbols()
    assert symbols['FTRDOSENTRY']==16
    for field,offset in (('NAME',0),('EXTENSION',8),('PARAMETER',9),('LENGTH',11),
                         ('SECTORCOUNT',13),('FIRSTSECTOR',14),('FIRSTTRACK',15)):
        assert symbols['FTRDOSENTRY.'+field]==offset
    partial=dict(missing_name_prefix_bytes=4,name_suffix_hex=tail[:4].hex(),
        extension=chr(tail[4]),parameter=int.from_bytes(tail[5:7],'little'),
        length=int.from_bytes(tail[7:9],'little'),sector_count=tail[9],first_sector=tail[10],first_track=tail[11])
    assert partial==dict(missing_name_prefix_bytes=4,name_suffix_hex='6d202020',
        extension='B',parameter=250,length=46,sector_count=67,first_sector=0,first_track=1)
    previous=partial['first_track']*16+partial['first_sector']+partial['sector_count']
    rows=[]
    rebuilt=bytearray(bytes.fromhex(partial['name_suffix_hex'])+partial['extension'].encode('ascii')+
        partial['parameter'].to_bytes(2,'little')+partial['length'].to_bytes(2,'little')+
        bytes((partial['sector_count'],partial['first_sector'],partial['first_track'])))
    for i in range(15):
        offset=12+16*i;raw=tail[offset:offset+16]
        # Проверка полей полного каталожного элемента и непрерывной цепочки размещения файлов.
        assert len(raw)==16 and all(32<=byte<127 for byte in raw[:8])
        parameter=int.from_bytes(raw[9:11],'little');length=int.from_bytes(raw[11:13],'little')
        count,sector,track=raw[13:16]
        assert count==(length+255)//256 and count>0 and sector<16 and track<160
        first=track*16+sector
        assert first==previous
        previous=first+count
        rows.append(dict(local_record=i+1,suffix_offset=offset,file_offset=0xC04+offset,
            name_hex=raw[:8].hex(),name=raw[:8].decode('ascii'),extension=chr(raw[8]),
            parameter=parameter,length=length,sector_count=count,first_sector=sector,first_track=track))
        # Обратная сериализация всех полей сохраняет исходные пробелы имён и порядок байтов.
        rebuilt.extend(bytes.fromhex(rows[-1]['name_hex'])+bytes((raw[8],))+
            parameter.to_bytes(2,'little')+length.to_bytes(2,'little')+bytes((count,sector,track)))
    assert bytes(rebuilt)==tail and previous==219
    assert image[:0x800].find(tail)<0
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],resource=path,
        logical_BAR_length=0xC04,allocated_BAR_length=0xD00,
        fragment_bytes=252,fragment_sha256=hashlib.sha256(tail).hexdigest(),
        partial_first_record=partial,complete_records=rows,complete_record_count=15,
        all_complete_record_lengths_match_sector_counts=True,all_allocations_contiguous=True,
        allocation_chain_first_LBA=16,allocation_chain_end_exclusive=219,
        shared_catalogue_suffixes=inspect_shared_catalogue_suffixes(
            image, {row['slot']:row for row in manifest['entries']}, tail),
        exact_reserialization=True,fragment_not_present_in_current_disk_directory=True,
        original_catalogue_sector_and_disk_identified=False,missing_name_prefix_reconstructed=False,
        reason_fragment_is_in_BAR_tail_proved=False,current_game_consumer_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/BARDirectoryFragmentInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def create_BAR_directory_candidate():
    """Отдельный кандидат физических STRUCT, без подключения к сборке и замены ручных исходников.

    Документация: ../../../Docs/AllocatedSectorSuffixes.md#кандидат-физической-разметки-каталога-bar
    """
    import re
    proof=inspect_BAR_directory_fragment()
    folder=ROOT/'Tools/Disasm/Research/BARDirectoryCandidate'
    folder.mkdir(exist_ok=True)
    active_structs=ROOT/'Includes/Structs/Include.inc'
    disk_structs=active_structs.with_name('Disk.inc')
    active_file=ROOT/'Source/Files/39_BAR.inc'
    active_before={p:p.read_bytes() for p in (active_structs,disk_structs,active_file)}
    text=disk_structs.read_text(encoding='utf-8-sig')
    full=re.search(r'(?m)^                struct FTrDosEntry\n.*?^                assert FTrDosEntry == #10',text,re.S)
    assert full
    full=full[0]
    assert full.count('ds 8, #00')+full.count('text 8, { #00 }')==1
    # TEXT имеет те же восемь байтов, инициализатор имени соответствует уже используемому FTrDosFileKey.
    full=full.replace('ds 8, #00','text 8, { #00 }')
    full='\n'.join(line.split(';')[0].rstrip().ljust(80)+'; '+line.split(';',1)[1].strip()
                   if ';' in line and line.split(';')[0].strip() else line for line in full.splitlines())
    fields=[('NameSuffix','text 4, { #00 }','последние четыре исходных байта имени, первая часть отсутствует'),
        ('Extension','db #00','исходный байт типа файла'),('Parameter','dw #0000','параметр записи, смысл зависит от типа'),
        ('Length','dw #0000','логическая длина в байтах'),('SectorCount','db #00','число выделенных секторов'),
        ('FirstSector','db #00','первый сектор, отсчёт от нуля'),('FirstTrack','db #00','первая логическая дорожка')]
    partial=['                struct FTrDosPartialEntry']
    partial += [(name.ljust(16)+op).ljust(80)+'; '+comment for name,op,comment in fields]
    partial += ['                ends','                assert FTrDosPartialEntry == #0C']
    header=['                ; Кандидат, не подключён к обычной сборке.',
        '                ; Документация [каталог в хвосте BAR](../../../../Docs/AllocatedSectorSuffixes.md#кандидат-физической-разметки-каталога-bar)']
    structs='\n'.join(header+[full,'']+partial+[''])
    from BARDirectoryFragment import render as render_directory,parse as parse_directory,validate_layout as validate_directory_layout
    original_tail=(ROOT/proof['resource']).read_bytes()
    source,directory_symbols=render_directory(original_tail,candidate=True)
    paths={folder/'Structs.inc':structs,folder/'CatalogueTail.asm':source}
    for path,content in paths.items():
        # Существующий кандидат не перезаписывается при отличиях, ручные изменения требуют отдельного сравнения.
        if path.exists():assert path.read_text(encoding='utf-8')==content,path
        else:path.write_text(content,encoding='utf-8')
    from VerifySources import structure_symbols
    original_layout=structure_symbols(active_structs)
    candidate_layout=structure_symbols(folder/'Structs.inc')
    validate_directory_layout(candidate_layout)
    # Сверка полного типа со всеми прежними смещениями и размеров неполного физического элемента.
    for name,value in original_layout.items():
        if name=='FTRDOSENTRY' or name.startswith('FTRDOSENTRY.'):
            assert candidate_layout[name]==value
    assert candidate_layout['FTRDOSPARTIALENTRY']==12
    assert candidate_layout['FTRDOSPARTIALENTRY.NAMESUFFIX']==0
    for name in ('EXTENSION','PARAMETER','LENGTH','SECTORCOUNT','FIRSTSECTOR','FIRSTTRACK'):
        assert candidate_layout['FTRDOSPARTIALENTRY.'+name]==original_layout['FTRDOSENTRY.'+name]-4
    # Независимое чтение опубликованных инициализаторов и сборка данных без ассемблера.
    rebuilt,parsed_symbols=parse_directory((folder/'CatalogueTail.asm').read_text(encoding='utf-8'))
    assert rebuilt==original_tail and parsed_symbols==directory_symbols
    assert all(p.read_bytes()==before for p,before in active_before.items())
    result=dict(passed=True,candidate_paths=[p.relative_to(ROOT).as_posix() for p in paths],
        candidate_sha256={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        physical_instances=16,serialized_bytes=len(rebuilt),original_tail_sha256=proof['fragment_sha256'],
        exact_original_bytes_matched=True,active_source_and_build_include_changed=False,
        candidate_structure_layout_checked_by_shared_parser=True,
        shared_directory_parser_symbols=len(parsed_symbols),
        active_partial_entry_declared=original_layout.get('FTRDOSPARTIALENTRY')==12,
        existing_full_entry_Name_proposed_as_TEXT8=True,partial_entry_bytes=12,
        assembly_executed=False,compiled_candidate_proved=False)
    (ROOT/'Tools/Disasm/Reports/BARDirectoryCandidateVerification.json').write_text(
        json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result


def main():
    reports=ROOT/'Tools/Disasm/Reports';manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes());entries={e['slot']:e for e in manifest['entries']}
    sm=json.loads((reports/'SourceMap.json').read_bytes());image=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes();rows=[];excluded=[]
    for fragment in sm:
        entry=entries[fragment['slot']];end=fragment['offset']+fragment['length'];length=entry['length']
        if fragment['kind']!='unclassified' or end<=length:continue
        if fragment['slot']==3:
            excluded.append(dict(path=fragment['path'],reason='BASIC имеет машинные модули после объявленной длины, общая классификация хвостом запрещена'));continue
        start=max(length,fragment['offset']);raw=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
        assert len(raw)==entry['allocated_length'] and entry['allocated_length']==entry['sector_count']*256
        assert raw==image[entry['offset']:entry['offset']+len(raw)]
        current=(ROOT/fragment['path']).read_bytes();assert current==raw[fragment['offset']:end]
        assert hashlib.sha256(current).hexdigest()==fragment['sha256']
        assert end<=entry['allocated_length'] and start>=length
        rows.append(dict(slot=fragment['slot'],name=entry['name'],old_path=fragment['path'],old_offset=fragment['offset'],old_length=fragment['length'],
            suffix_offset=start,suffix_length=end-start,declared_length=length,allocated_length=entry['allocated_length'],
            suffix_sha256=hashlib.sha256(raw[start:end]).hexdigest(),logical_prefix_kept_unknown=start-fragment['offset'],
            all_bytes_preserved=True,unused_proved=False,game_reader_or_writer_proved=False))
    assert len(rows)==16 and sum(r['suffix_length'] for r in rows)==2558
    assert sum(r['logical_prefix_kept_unknown']>0 for r in rows)==2
    result=dict(passed=True,method='original_disk_catalog_declared_length_and_allocated_sector_boundaries',
        source_map_sha256=hashlib.sha256((reports/'SourceMap.json').read_bytes()).hexdigest(),records=rows,
        selected_ranges=16,physical_suffix_bytes=2558,basic_ranges_excluded=excluded,
        classification_scope='physical_allocated_suffix_only_not_game_semantics',
        no_direct_or_indirect_reader_absence_assumed=True,source_map_changed=False,assembly_executed=False,native_execution=False)
    (reports/'AllocatedSectorSuffixInspection.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('records','basic_ranges_excluded')},indent=2))


if __name__=='__main__':main()
