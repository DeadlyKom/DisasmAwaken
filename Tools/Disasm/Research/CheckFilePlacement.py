"""Сверка реальных DISP, ENT и физических смещений файловых включений с SourceMap без сборки."""
from pathlib import Path
import json,re,sys
ROOT=Path(__file__).resolve().parents[3]


def archive_placement(path,slot,text,disk):
 # Архивные файлы имеют отдельные декодеры, основной SourceMap описывает действующие файлы.
 tools=str(ROOT/'Tools/Disasm')
 if tools not in sys.path:sys.path.insert(0,tools)
 from CheckArchiveEngineSource import ARCHIVE,ORIGIN,compare_source
 from CheckArchiveStartSource import layer_macro
 # Контексты загрузки взяты из существующих архивных верификаторов, параметр каталога ENGINE не является адресом его запуска.
 inputs={44:('44__K-II.d2.B',0),45:('45_RUN.C',0x6000),
         46:('46_ENGINE.C',ORIGIN),47:('47_START.C',0x6000)}
 name,origin=inputs[slot]
 raw=(ARCHIVE/(name+'.sectors.bin')).read_bytes()
 header=disk[16*slot:16*(slot+1)]
 offset=(header[15]*16+header[14])*256
 size=header[13]*256
 assert header[0]==0 and len(raw)==size and raw==disk[offset:offset+size]
 instructions,structured=compare_source(raw,path,origin,
     macros=layer_macro() if slot==47 else None,driver_text=text)
 lines=[line.split(';',1)[0].strip() for line in text.splitlines()]
 return dict(slot=slot,path=path.relative_to(ROOT).as_posix(),origin=origin,
     disk_offset=offset,physical_bytes=size,instructions=instructions,structured_bytes=structured,
     ranges=sum(bool(re.match(r'(include|incbin)\s+"',line,re.I)) for line in lines),
     physical_assertions=sum(bool(re.fullmatch(r'assert \$ == #[0-9A-Fa-f]+',line,re.I)) for line in lines))


def audit(overrides=None):
 source_map=json.loads((ROOT/'Tools/Disasm/Reports/SourceMap.json').read_text('utf-8'));errors=[];checked=0;assertions=0;files=0;archives=[]
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 for path in sorted((ROOT/'Source/Files').glob('*.inc')):
  match=re.match(r'(\d+)_',path.name)
  if not match:continue
  slot=int(match[1]);entries=[e for e in source_map if e['slot']==slot];position=0;origin=None;seen=[];files+=1
  text=(overrides or {}).get(path.name,path.read_text('utf-8'))
  if slot in (44,45,46,47):
   try:archive=archive_placement(path,slot,text,disk)
   except (AssertionError,ValueError,IndexError,KeyError,OSError) as error:
    detail=str(error).replace(str(ROOT)+'\\','').replace(str(ROOT)+'/','')
    errors.append(dict(file=path.name,kind='archive_source_placement',error_type=type(error).__name__,detail=detail))
   else:
    archives.append(archive);checked+=archive['ranges'];assertions+=archive['physical_assertions']
   continue
  for number,line in enumerate(text.splitlines(),1):
   code=line.split(';',1)[0].strip()
   if not code:continue
   item=re.fullmatch(r'assert \$ == #([0-9A-Fa-f]+)',code,re.I)
   if item:
    assertions+=1
    if position!=int(item[1],16):errors.append(dict(file=path.name,line=number,kind='physical_assertion',expected=int(item[1],16),actual=position))
    continue
   item=re.fullmatch(r'disp #([0-9A-Fa-f]+)',code,re.I)
   if item:
    if origin is not None:errors.append(dict(file=path.name,line=number,kind='nested_disp'))
    origin=int(item[1],16);continue
   if code.lower()=='ent':
    if origin is None:errors.append(dict(file=path.name,line=number,kind='ent_without_disp'))
    origin=None;continue
   item=re.fullmatch(r'(include|incbin) "([^"]+)"',code,re.I)
   if item:
    target=(path.parent/item[2]).resolve();relative=target.relative_to(ROOT).as_posix();matches=[e for e in entries if e['path']==relative]
    if len(matches)!=1:errors.append(dict(file=path.name,line=number,kind='ambiguous_map_entry',target=relative,matches=len(matches)));continue
    entry=matches[0];checked+=1;seen.append(relative)
    if position!=entry['offset']:errors.append(dict(file=path.name,line=number,kind='physical_offset',target=relative,expected=entry['offset'],actual=position))
    # INC BIN не содержит собственных меток, логический адрес ресурса в реестре не требует DISP.
    if item[1].lower()=='include' and origin!=entry['origin']:errors.append(dict(file=path.name,line=number,kind='logical_origin',target=relative,expected=entry['origin'],actual=origin))
    position+=entry['length']
    if origin is not None:origin+=entry['length']
    continue
   errors.append(dict(file=path.name,line=number,kind='unsupported_directive',text=code))
  if origin is not None:errors.append(dict(file=path.name,kind='unterminated_disp'))
  missing=[e['path'] for e in entries if e['path'] not in seen]
  if missing:errors.append(dict(file=path.name,kind='missing_ranges',paths=missing))
 return dict(method='active_source_map_and_archived_original_bytes_include_order_offsets_and_origins',passed=not errors,
     files=files,ranges_checked=checked,physical_assertions_checked=assertions,archives=archives,
     archive_instructions_checked=sum(row['instructions'] for row in archives),
     archive_physical_bytes_checked=sum(row['physical_bytes'] for row in archives),errors=errors,assembly_executed=False)


def main():
 report=audit()
 # Контроль чувствительности выполняется только над строкой в памяти, файлы проекта не меняются.
 text=(ROOT/'Source/Files/06_D3D.inc').read_text('utf-8');needle='disp #E13C\n                include \"../D3D/SetupPreviewModel.asm\"';assert text.count(needle)==1
 probe=audit({'06_D3D.inc':text.replace(needle,needle.replace('#E13C','#E0B5'))})
 assert not probe['passed'] and any(e['kind']=='logical_origin' and e.get('target')=='Source/D3D/SetupPreviewModel.asm' and e['actual']==0xE0B5 and e['expected']==0xE13C for e in probe['errors'])
 report['misplaced_code_probe_rejected']=True
 # Каждая архивная ветвь должна отвергать конкретное нарушение собственного драйвера.
 mutations=(('44_BASIC.inc','#0004, #00E0','#0005, #00E0'),
            ('45_RUN.inc','disp #6000','disp #6001'),
            ('46_ENGINE.inc','disp #4000','disp #4001'),
            ('47_START.inc','disp #C000','disp #C001'))
 probes=[]
 for name,before,after in mutations:
  text=(ROOT/'Source/Files'/name).read_text('utf-8');assert text.count(before)==1
  probe=audit({name:text.replace(before,after)})
  assert not probe['passed'] and any(e['file']==name and e['kind']=='archive_source_placement' for e in probe['errors'])
  probes.append(dict(file=name,mutation=[before,after],rejected=True))
 report['archive_negative_probes']=probes
 (ROOT/'Tools/Disasm/Reports/FilePlacementVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2));raise SystemExit(0 if report['passed'] else 1)


if __name__=='__main__':main()
