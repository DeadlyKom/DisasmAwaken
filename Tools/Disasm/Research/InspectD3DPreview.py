"""Отдельная статическая разведка D3D банка 4 по исходным внешним вызовам, без экспорта исходников и сборки."""
from pathlib import Path
import hashlib,json,sys
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'Tools/Disasm/Research'))
import Analyze
from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256
from CheckControlsArchivedHyperEffect import read_entry


def compare_archive(current, code):
    assert hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    with ZipFile(ARCHIVE) as archive:
        origin, old, _ = read_entry(archive.read('awk6.trd'), b'D3D     C')
    assert origin == 0xC000 and len(old) == len(current) == 15978
    functions = json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes())
    station_entries = {row['address']: row['name'] for row in functions if row['region'] == 'Station'}
    preview_functions = {row['name']: row for row in functions if row['region'] == 'D3D'}
    calls = (
        (0xE0D5, 0xBAFE, 0xBD08, 'DrawPreviewPrices', 'PrintText'),
        (0xE0FC, 0xA478, 0xA380, 'DrawPreviewPrices', 'SkipCrRecords'),
        (0xE109, 0xA466, 0xA36E, 'DrawPreviewPrices', 'PrintAfterCR'),
        (0xE114, 0xA466, 0xA36E, 'DrawPreviewPrices', 'PrintAfterCR'),
        (0xE135, 0xA488, 0xA390, 'CountPreviewTextRows', 'SkipLfRecords'),
        (0xE138, 0xA925, 0xA82D, 'CountPreviewTextRows', 'CountTextRows'),
        (0xE166, 0xA488, 0xA390, 'PrintPreviewTextRows', 'SkipLfRecords'),
        (0xE16D, 0xA93B, 0xA843, 'PrintPreviewTextRows', 'PrintFromRow'),
    )
    normalized = bytearray(old)
    operands = []
    for pc, old_target, target, owner, callee in calls:
        offset = pc - origin
        before = b'\xCD' + old_target.to_bytes(2, 'little')
        after = b'\xCD' + target.to_bytes(2, 'little')
        assert old[offset:offset+3] == before
        assert current[offset:offset+3] == bytes.fromhex(code[pc]['hex']) == after
        function = preview_functions[owner]
        assert function['offset'] <= offset < function['end_offset']
        assert station_entries[target] == callee
        normalized[offset:offset+3] = after
        operands.append(dict(PC=pc, function=owner, old_target=old_target, current_target=target,
                             current_target_function=callee, original_hex=before.hex(), current_hex=after.hex()))
    assert normalized == current
    changes = [origin + index for index, (before, after) in enumerate(zip(old, current, strict=True)) if before != after]
    assert changes == [pc + part for pc, *_ in calls for part in (1, 2)]
    # Обе пары каждого штатного смещения читаются по исходным байтам каталога.
    model_headers = []
    for offset in range(0, 0x2C, 2):
        pointer = int.from_bytes(current[0x1000+offset:0x1002+offset], 'little')
        assert 0xF000 <= pointer < 0xFF00
        size, header = current[pointer-origin:pointer-origin+2]
        assert size in (96, 109, 120) and header in (2, 3)
        model_headers.append(dict(pointer_offset=offset, model_address=pointer, size=size, header=header))
    assert len({row['model_address'] for row in model_headers}) == 10
    assert all(first['model_address'] == second['model_address']
               for first, second in zip(model_headers[::2], model_headers[1::2], strict=True))
    return dict(archive_sha256=ARCHIVE_SHA256, archived_file='awk6.trd:D3D.C',
                logical_bytes=len(current), archived_sha256=hashlib.sha256(old).hexdigest(),
                current_sha256=hashlib.sha256(current).hexdigest(), different_addresses=changes,
                retargeted_calls=operands, reconstructed_current_file_is_byte_identical=True,
                original_catalogue_headers=model_headers, original_catalogue_bit7_set_count=0,
                queue_flags_for_unchanged_catalogue=[0, 1])


def main():
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'));station=next(g for g in flow if g['name']=='Station');calls=[c for c in station['unresolved'] if c.get('bank')==4 and c.get('target',0)>=0xC000];roots=sorted({c['target'] for c in calls})
 assert roots==[0xE07F,0xE0B5,0xE0C5,0xE124,0xE13C,0xE154]
 # Разведка по дополнительным исходным корням не заменяет карту уже выделенных исходников проекта.
 result=Analyze.analyze('D3D',extra_roots=roots,initial_bank=4);raw=Analyze.payload(6)
 assert not result['overlaps'] and all(raw[i['offset']:i['offset']+len(bytes.fromhex(i['hex']))]==bytes.fromhex(i['hex']) for i in result['instructions'])
 code={i['address']:i for i in result['instructions']}
 assert code[0xE0AD]['operation']=='CALL #EC28' and code[0xE0B0]['operation']=='EI' and code[0xE0B1]['operation']=='CALL #6364' and code[0xE0B4]['operation']=='RET'
 # Фиксация исходных байтов заголовков по назначениям двух опорных групп помощника 6364.
 import re
 helper=[i for i in station['instructions'] if 0x6364<=i['address']<0x6396]
 helper_targets=[]
 for i in helper:
  match=re.fullmatch(r'LD \(#([0-9A-F]+)\),A',i['operation'])
  if match:
   address=int(match[1],16);helper_targets.append(dict(address=address,disk_byte_bank4=raw[address-0xC000]))
 assert len(helper_targets)==13
 report=dict(method='static_original_bank4_trace_from_station_calls_without_source_export',passed=True,slot=6,bank=4,load_address=0xC000,logical_bytes=15978,sector_bytes=len(raw),sector_sha256=hashlib.sha256(raw).hexdigest(),external_entries=roots,external_calls=calls,instruction_count=result['instruction_count'],code_bytes=result['code_bytes'],overlaps=result['overlaps'],unresolved=result['unresolved'],decoded_sequence_sha256=hashlib.sha256('\n'.join(format(i['address'],'04X')+':'+i['hex'] for i in result['instructions']).encode('ascii')).hexdigest(),preview_tail=[code[a] for a in (0xE0AD,0xE0B0,0xE0B1,0xE0B4)],source_map_modified=False,source_export_executed=False,contracts_proved=False,fixed_helper_6364_bank4_disk_targets=helper_targets,helper_6364_observed_positive_face_header_roles_proved=True,irq_executed=False,native_execution=False,assembly_executed=False)
 registered = {row['address']: row for group in flow if group['name'] == 'D3D' for row in group['instructions']}
 report['archive_comparison'] = compare_archive(raw[:report['logical_bytes']], registered)
 (ROOT/'Tools/Disasm/Reports/D3DPreviewDiscovery.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:v for k,v in report.items() if k not in ('external_calls','unresolved','preview_tail','fixed_helper_6364_bank4_disk_targets','archive_comparison')},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
