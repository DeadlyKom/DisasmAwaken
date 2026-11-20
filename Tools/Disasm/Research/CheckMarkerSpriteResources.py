"""Проверка фактических ресурсов, строк и фаз, без ассемблера и без переупаковки образа."""
from pathlib import Path
import hashlib,json
import re
from zipfile import ZipFile
from MarkerSpriteTables import RESOURCES
from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckControlsArchivedHyperEffect import read_entry
ROOT=Path(__file__).resolve().parents[3]


def archived_markers():
 sources,_,_=load_sources()
 source=next(row for row in sources if row['member']=='awk6.trd' and row['name']=='KARTA   a')
 lines=source['content'].split(b'\r')
 with ZipFile(ARCHIVE) as archive:
  origin,compiled,_=read_entry(archive.read('awk6.trd'),b'KARTA   C')
 assert origin==0xC000
 result={}
 pattern=re.compile(rb'\x06[\x80-\x8f]\x05g\x06\x83(%[01]{8}|0),(%[01]{8}|0)')
 for (name,address),identifier in zip(RESOURCES,(b'SPLUS',b'SMINI',b'STREUG',b'SNULL',b'SKREST',b'SQUADR')):
  index=lines.index(identifier);data=bytearray()
  # Сверка каждой авторской пары DB, включая нулевые конечные пары всех фаз.
  for line in lines[index+1:index+65]:
   match=pattern.fullmatch(line);assert match,(identifier,line)
   data.extend(int(value[1:],2) if value.startswith(b'%') else 0 for value in match.groups())
  assert len(data)==128 and compiled[address-origin:address-origin+128]==data
  result[name]=(bytes(data),dict(archived_identifier=identifier.decode('ascii'),
   source='awk6.trd:KARTA.a',label_line=index+1,first_DB_line=index+2,last_DB_line=index+65,
   authored_pair_lines=64,compiled_source='awk6.trd:KARTA.C'))
 return result


def current_phase_fields(text):
 # Проверка реального порядка и однобайтового размера всех физических полей.
 blocks=re.findall(r'^\s*struct FMapMarkerPhase\s*$(.*?)^\s*ends\s*$',text,re.M|re.S)
 assert len(blocks)==1,'FMapMarkerPhase declaration count'
 lines=[line.split(';',1)[0].strip() for line in blocks[0].splitlines()]
 fields=[f'Row{row}{side}' for row in range(7) for side in ('Left','Right')]+['UnknownTail0','UnknownTail1']
 assert all(
  re.fullmatch(re.escape(name)+r'\s+db\s+#00',line)
  for name,line in zip(fields,[line for line in lines if line]))
 assert len([line for line in lines if line])==len(fields),'FMapMarkerPhase field count'
 return fields


def current_resource_bytes(text,name,address):
 # Разбор только существующего буквального формата, посторонние команды не пропускаются.
 lines=[line.split(';',1)[0].strip() for line in text.splitlines()]
 lines=[line for line in lines if line]
 assert lines[:3]==['module MapMarkerSprites','module '+name,'assert $ == #'+format(address,'04X')]
 assert lines[-3:]==['assert $ == #'+format(address+128,'04X'),'endmodule','endmodule']
 assert len(lines)==14,'marker source statement count'
 data=bytearray()
 for phase,line in enumerate(lines[3:-3]):
  match=re.fullmatch(r'Phase'+str(phase)+r':\s+FMapMarkerPhase\s*\{([^}]+)\}',line)
  assert match,('marker phase declaration',name,phase)
  tokens=[value.strip() for value in match[1].split(',')]
  assert len(tokens)==16 and all(re.fullmatch(r'#[0-9A-Fa-f]{2}',value) for value in tokens)
  data.extend(int(value[1:],16) for value in tokens)
 return bytes(data)


def main():
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'));entry=next(e for e in manifest['entries'] if e['slot']==7)
 source=(ROOT/(entry['path']+'.sectors.bin')).read_bytes();rows=0;records=[]
 archived=archived_markers()
 structure_path='Includes/Structs/Include.inc'
 structure_bytes=(ROOT/structure_path).read_bytes()
 fields=current_phase_fields(structure_bytes.decode('utf-8-sig'))
 for name,address in RESOURCES:
  data=source[address-0xC000:address-0xC000+128];assert len(data)==128
  archived_data,provenance=archived[name];assert data==archived_data
  path='Source/Map/Resources/Marker'+name+'.asm';current=(ROOT/path).read_bytes()
  # Сверка текущих физических инициализаторов с исходными байтами KARTA.
  assert current_resource_bytes(current.decode('utf-8-sig'),name,address)==data,(path,'current source bytes')
  # Проверка каждой двухбайтовой строки относительно нулевой фазы, включая сохранённый конец.
  for phase in range(8):
   for row in range(8):
    base=int.from_bytes(data[2*row:2*row+2],'big');actual=int.from_bytes(data[phase*16+2*row:phase*16+2*row+2],'big')
    assert actual==base>>phase,(name,phase,row);rows+=1
   assert data[phase*16+14:phase*16+16]==bytes(2)
  records.append(dict(name=name,address=address,sha256=hashlib.sha256(data).hexdigest(),archived_provenance=provenance,
   current_source_path=path,current_source_sha256=hashlib.sha256(current).hexdigest(),current_initializer_bytes_matched=True))
 report=dict(passed=True,resources=records,bytes_checked=768,phase_records=48,row_words_checked=rows,
  method='all_original_marker_phase_words_against_independent_16_bit_right_shifts',
  renderer_reads_seven_rows=True,preserved_unknown_tail_bytes=96,global_tail_purpose_proved=False,
  source_archive_sha256=ARCHIVE_SHA256,all_authored_DB_bytes_matched=True,
  exact_archived_compiled_marker_block_matched=True,
  current_initializer_bytes_checked=768,current_phase_records_checked=48,
  current_structure_path=structure_path,current_structure_sha256=hashlib.sha256(structure_bytes).hexdigest(),
  current_structure_fields=fields,current_literal_source_layout_checked=True,
  current_source_check_scope='strict_literal_declarations_only_not_assembler_or_include_placement_proof',
  native_execution=False,assembly_executed=False,semantic_completeness_proved=False)
 (ROOT/'Tools/Disasm/Reports/MarkerSpriteResourcesVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps({k:v for k,v in report.items() if k!='resources'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
