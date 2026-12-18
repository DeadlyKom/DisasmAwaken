"""Физические суффиксы небейсиковых файлов, длина каталога не используется как доказательство неиспользуемости."""
import hashlib,json
from CheckIntro import ROOT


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
