"""Извлечение исследовательского представления исходных заметок без изменения сборочных ресурсов.

Документация: ../../../Docs/ActionEmbeddedNotes.md
Документация: ../../../Docs/ActionNewsOrdersAndJumpCost.md
"""
from pathlib import Path
import hashlib,json,re
from CheckIntro import ROOT
from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources


def inspect_order_description(notes, action, disk, entry):
    """Несовпадение полного старого описания и физической длины ORDER."""
    assert notes.endswith('ВЕС (B),ЕС'.encode('cp866'))
    assert hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    sources, _, _ = load_sources(ARCHIVE)
    source = next(row for row in sources if row['member'] == 'awk6.trd'
                  and row['name'] == 'DATA_M  a')
    lines = source['content'].split(b'\r')
    assert lines[876] == b'ORDER'
    declarations = lines[877:885]
    assert len(declarations) == 8
    for index in range(0, 8, 2):
        assert b'\x05g' in declarations[index] and declarations[index].endswith(b'#FF')
        assert b'\x05i' in declarations[index+1] and declarations[index+1].endswith(b'15')
    descriptions = lines[885:894]
    assert 'НОМЕР ПЛАНЕТЫ (B)' in [row.decode('cp866') for row in descriptions]
    # Проверка объявленного размера ведётся по физическим байтам текущего
    # ACTION, комментарий другой редакции не превращает запись в 17-байтовую.
    offset = 0x3C48
    physical = action[offset:offset+64]
    assert physical == (b'\xFF' + bytes(15))*4
    assert physical == disk[entry['offset']+offset:entry['offset']+offset+64]
    widths = (4, 4, 4, 2, 1, 1)
    assert 1 + sum(widths) == 17
    return dict(archive_sha256=ARCHIVE_SHA256, member=source['member'], source=source['name'],
        source_sha256=hashlib.sha256(source['content']).hexdigest(),
        source_lines=[dict(line=877+index, raw_hex=raw.hex(), text=raw.decode('cp866'))
            for index, raw in enumerate(lines[876:894])],
        declared_records=4, declared_record_bytes=16, actual_current_record_bytes=16,
        current_file_offset=offset, current_physical_bytes_sha256=hashlib.sha256(physical).hexdigest(),
        full_archive_description_body_widths=list(widths),
        full_archive_description_bytes_with_marker=17,
        embedded_note_ends_mid_weight_comment=True,
        archived_planet_byte_is_beyond_declared_record_if_fields_are_sequential=True,
        current_field_offsets_or_marker_semantics_proved=False,
        original_record_size_or_game_code_modified=False)


def main():
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
    entry=next(e for e in manifest['entries'] if e['slot']==17)
    start,end=0x516F,0x6000
    source=(ROOT/(entry['path']+'.bin')).read_bytes();raw=source[start:end]
    # Проверка совпадения физического образа, извлечённого файла и ресурса текущих исходников.
    original=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw==original[entry['offset']+start:entry['offset']+end]
    source_map=json.loads((ROOT/'Tools/Disasm/Reports/SourceMap.json').read_bytes())
    resource=next(row['path'] for row in source_map if row['slot']==17 and row['offset']==start and row['length']==end-start)
    assert raw==(ROOT/resource).read_bytes() and len(raw)==3729
    decoded=raw.decode('cp866');assert decoded.encode('cp866')==raw
    assert b'\n' not in raw and '\u0421\u0420\u0415\u0414\u041d\u0418\u0419' in decoded
    # Создание представления с явными управляющими байтами, имена не переносятся автоматически в код.
    rendered=''.join('\n' if byte==13 else f'\\x{byte:02X}' if byte<32 or byte==127 else bytes([byte]).decode('cp866') for byte in raw)
    path=ROOT/'Tools/Disasm/Research/Evidence/ActionEmbeddedNotes.txt'
    if path.exists():assert path.read_text('utf-8').replace('\r\n','\n')==rendered
    else:path.parent.mkdir(parents=True,exist_ok=True);path.write_text(rendered,'utf-8')
    labels=re.findall(r'(?m)^([A-Z][A-Z0-9]*):',rendered)
    result=dict(passed=True,method='physical_original_bytes_with_lossless_cp866_interpretation',
        slot=17,file_offset=start,length=len(raw),runtime_range=[0xB16F,0xBFFF],
        image_offset=entry['offset']+start,sha256=hashlib.sha256(raw).hexdigest(),
        source_resource=resource,decoded_evidence='Tools/Disasm/Research/Evidence/ActionEmbeddedNotes.txt',
        visible_labels=labels,control_bytes_rendered_as_hex=True,original_resource_modified=False,
        source_map_classification_changed=False,live_game_consumer_proved=False,
        labels_and_layout_of_current_binary_automatically_assumed=False,
        complete_document_present=False,assembly_executed=False,native_execution=False)
    result['source_script_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result['order_description_size_mismatch']=inspect_order_description(raw,source,original,entry)
    report=ROOT/'Tools/Disasm/Reports/ActionEmbeddedNotesInspection.json'
    if report.exists():
        previous=json.loads(report.read_bytes());assert (previous['slot'],previous['file_offset'],previous['length'],previous['sha256'])==(17,start,len(raw),result['sha256'])
        report=ROOT/'Tools/Disasm/Reports/ActionEmbeddedNotesVerification.json'
        result['historical_inspection_preserved']=True
        result['current_source_kind']=next(row['kind'] for row in source_map if row['path']==resource)
    report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
