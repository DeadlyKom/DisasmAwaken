"""Фактические писатели изменяемых операндов карты, раздельно настройка окна и режим хвостовых масок."""
from pathlib import Path
from hashlib import sha256
import json,re
from ClipIntersectionFacts import CLIP_CORNERS, CLIP_WINDOW_OPERANDS
from ArcDispatcherFacts import ARC_WINDOW_OPERANDS, ARC_HALF_OPERANDS, ARC_LIMIT_OPERANDS, RASTER_COLUMN_OPERANDS
ROOT=Path(__file__).resolve().parents[3]


def main():
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'));instructions=[i for g in flow if g['name']=='Map' for i in g['instructions'] if i['slot']==7]
 symbols=json.loads((ROOT/'Tools/Disasm/Reports/Symbols.json').read_text('utf-8'));records=[]
 disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest() == manifest['sha256']
 karta = next(row for row in manifest['entries'] if row['slot'] == 7)
 for row in instructions:
  raw = bytes.fromhex(row['hex'])
  offset = karta['offset'] + row['offset']
  assert disk[offset:offset + len(raw)] == raw
 # Поиск только прямых фактических записей в двух доказанных областях исходного кода.
 for i in instructions:
  phase='window_setup' if 0xD0C3<=i['address']<0xD1AC else 'arc_tail_mode' if 0xDFC3<=i['address']<0xDFD8 else None
  if phase is None:continue
  m=re.fullmatch(r'LD \(#([0-9A-F]+)\),(A|HL|DE|BC|SP)',i['operation'])
  if not m:continue
  target=int(m[1],16);width=1 if m[2]=='A' else 2;owners=[]
  for address in range(target,target+width):
   owner=next((op for op in instructions if op['address']<=address<op['address']+len(bytes.fromhex(op['hex']))),None)
   owners.append(None if owner is None else dict(address=owner['address'],operation=owner['operation'],byte_offset=address-owner['address']))
  records.append(dict(phase=phase,writer=i['address'],register=m[2],target=target,width=width,instruction_owners=owners,
   existing_symbols=[name for name,value in symbols.items() if value==target and name.startswith(('Map','FProjected'))]))
 variables = (ROOT / 'Includes/Variables/Map.inc').read_text('utf-8')
 for module, operands in (('MapClipState', CLIP_WINDOW_OPERANDS), ('MapArcPatch', ARC_WINDOW_OPERANDS)):
  declarations = variables.split('module ' + module, 1)[1].split('endmodule', 1)[0]
  for reader, (writer, name) in operands.items():
   row, = [candidate for candidate in records if candidate['phase'] == 'window_setup' and candidate['writer'] == writer]
   width = 2 if reader in CLIP_CORNERS else 1
   assert row['target'] == reader + 1 and row['width'] == width
   assert [(owner['address'], owner['byte_offset']) for owner in row['instruction_owners']] == [
       (reader, byte_offset) for byte_offset in range(1, width + 1)]
   binding, = re.findall(rf'^{name}\s+equ\s+#([0-9A-F]{{4}})\b', declarations, re.M | re.I)
   assert int(binding, 16) == reader + 1
   row['existing_symbols'].append(f'{module}.{name}')
 setup_records = [row for row in records if row['phase'] == 'window_setup']
 assert sum(row['width'] for row in setup_records) == 69 and all(row['existing_symbols'] for row in setup_records)
 report=dict(passed=True,method='direct_original_map_writers_to_actual_instruction_bytes_and_data_addresses',
  writes=records,write_instructions=len(records),distinct_target_bytes=len({a for row in records for a in range(row['target'],row['target']+row['width'])}),
  original_disk_sha256=manifest['sha256'],original_KARTA_instruction_positions=len(instructions),
  named_clip_operands_checked=len(CLIP_WINDOW_OPERANDS), named_raster_column_operands_checked=len(RASTER_COLUMN_OPERANDS),
  named_arc_half_operands_checked=len(ARC_HALF_OPERANDS), named_arc_limit_operands_checked=len(ARC_LIMIT_OPERANDS),
  all_window_setup_writes_named=True, window_setup_write_instructions=len(setup_records),
  setup_execution_proved=False,all_game_writers_proved=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/MapRuntimeWrites.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps({k:v for k,v in report.items() if k!='writes'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
