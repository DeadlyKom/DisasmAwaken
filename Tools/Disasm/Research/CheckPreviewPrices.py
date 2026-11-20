"""Реальные списки цен D3D и временные разделители против независимого текста и полного bitmap.

Документация: ../../../Docs/PreviewPrices.md
Документация: ../../../Docs/RowHover.md
"""
from pathlib import Path
from collections import Counter
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,H,L,D,E,SP
from Analyze import payload
from CheckRowHighlight import make_context
from CheckTextStream import reference
from CheckPreviewDescriptions import paint_positions
from PreviewPriceOracle import calculate
from CheckPreviewFrame import FrameRefreshTrace
from hashlib import sha256


def inspect_skimmer_market_row_counts():
 """Счётчик исходного каталога при обычной политике текста, без подмены D3D."""
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert sha256(disk).hexdigest()==manifest['sha256']
 entry=next(row for row in manifest['entries'] if row['slot']==6)
 raw=disk[entry['offset']:entry['offset']+entry['allocated_length']]
 assert raw==bytes(payload(6))
 _,_,banks=make_context()
 template=bytearray(65536)
 template[0x4000:0x8000]=bytes(banks[5]);template[0x8000:0xC000]=bytes(banks[2])
 template[0xC000:0xC000+len(raw)]=raw
 widths=template[0x8900:0x8A00]
 station_entry=next(row for row in manifest['entries'] if row['slot']==4)
 assert widths==disk[station_entry['offset']+0x2900:station_entry['offset']+0x2A00]
 columns=list(template[a] for a in (0xBD73,0xBD7E,0xBD89,0xBD94,0xBD9F));columns[0]=36
 domains={index:set() for index in range(4)};reference_cases=CPU_cases=0
 for index in range(4):
  start=after_cr(template,0xCE99,index+1)
  for width in range(4,33):
   for height in range(3,25):
    # Расчёт счётчика по реальному суффиксу, переполнение строки пропускает её остаток.
    result=reference(template[start:],widths,0,24,width*8-4,height*8-11,
                     0,columns,(3,4),32)
    count=(((result[2]-24)&255)//8)+1
    assert 1<=count<=4-index
    domains[index].add(count);reference_cases+=1
    if width not in (4,8,16,32) or height not in (3,4,10,17,24):continue
    m=bytearray(template);m[0xCE8C]=0xA7;m[0xBD73]=36;m[0xBD26]=0
    m[0xAEAB]=height*8-11;m[0xAEB3]=width*8-4
    m[0xAEBB]=3;m[0xAEBF]=0;m[0xAEC7]=4;m[0xAECB]=0
    m[0x7FFE:0x8000]=bytes([255,63])
    cpu=Simulator(m)
    cpu.registers[:]=get_registers(dict(PC=0xE0C5,SP=0x7FFE,AF=0x0100,HL=0,
                                      IX=0x2468,IY=0x5C3A),None,False)
    cpu.registers[16]=index
    for _ in range(100000):
     if cpu.registers[24]==0x3FFF:break
     cpu.run()
    else:raise AssertionError(('Каталог не вернулся',index,width,height))
    assert cpu.registers[16]==count and cpu.registers[SP]==0x8000
    assert m[0xE148]==index
    CPU_cases+=1
 assert reference_cases==2552 and CPU_cases==80
 # Расчёт верхней границы индекса даже при возврате пиксельной высоты вместо строки.
 maximum=max(index+8*count for index,values in domains.items() for count in values)
 assert maximum==32
 report=dict(passed=True,original_disk_sha256=manifest['sha256'],
     reference_cases=reference_cases,original_CPU_cases=CPU_cases,
     window_width_cells=list(range(4,33)),heights=list(range(3,25)),text_style=0,origin=[3,4],
     counts_by_base={str(k):sorted(v) for k,v in domains.items()},
     bounded_by_remaining_original_records=True,full_panel_or_hover_executed=False,
     index_upper_bound_including_late_hover_failure=maximum,
     fresh_hover_counter_from_this_catalog_required=True,
     arbitrary_text_styles_or_modified_texts_exhausted=False,IRQ_executed=False,
     assembly_executed=False,native_execution=False)
 (ROOT/'Tools/Disasm/Reports/SkimmerMarketRowCountsVerification.json').write_text(
     json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(report,ensure_ascii=False))


def after_cr(m,start,count):
 for _ in range(count):start=m.index(13,start)+1
 return start


def main(*, inspect_stores=False):
 _,_,banks=make_context();raw=payload(6);template=bytearray(65536);template[0x4000:0x8000]=bytes(banks[5]);template[0x8000:0xC000]=bytes(banks[2]);template[0xC000:0xC000+len(raw)]=raw;template[0x4000:0x5B00]=bytes((i*73+(i>>8)*19+17)&255 for i in range(0x1B00))
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False);cases=glyphs=karen=0
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes());opcode_rows=[]
 for region in flow:
  if region['name'] not in ('D3D','Station'):continue
  for row in region['instructions']:
   code=bytes.fromhex(row['hex']);size=4 if code[:2] in (b'\xdd\xcb',b'\xfd\xcb') else 2 if code[0] in (0xCB,0xDD,0xED,0xFD) else 1
   opcode_rows.append(dict(address=row['address'],hex=code[:size].hex()))
 trace=FrameRefreshTrace(opcode_rows,0);seeds=set();costs=[];own_costs=set();target_counts=Counter();store_cases=0
 def execute(selector,owned,index,width,height,origin):
  nonlocal cases,glyphs,karen,store_cases
  m=bytearray(template);s=Simulator(m);s.registers[:]=initial;r=s.registers;r[A]=selector;r[H]=owned;r[L]=(selector*29+index)&255;r[16]=index;r[17]=(selector*11+index*3)&255;m[0xCE8C]=0xA7;m[0xBD73]=36;m[0xAEAB]=height;m[0xAEB3]=width;m[0xAEBB]=origin[0];m[0xAEBF]=0;m[0xAEC7]=origin[1];m[0xAECB]=0;m[0xBD26]=0;m[0x7FFE:0x8000]=bytes([255,63])
  oracle=calculate(m,selector,owned,index,0x36C9,0x247A);glyphs+=oracle['glyphs'];karen+=oracle['karen'];expected=oracle['registers'];screen=oracle['screen'];expected_bank=oracle['bank']
  seed=cases&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;before=r.copy();seeds.add(seed)
  trace.initial_r=seed;trace.m1=trace.steps=0;trace.prefix_counts.clear();r[24]=0xE0C5;own=0;observed=[]
  # Проверка полного R двух реальных текстовых проходов и всех вызванных глифов, собственного кода отдельно.
  for _ in range(1000000):
   pc=r[24]
   if pc==0x3FFF:break
   # Проверка настоящего адреса временного разделителя, ожидание уже вычислено независимой моделью текста.
   if inspect_stores and pc in (0xE101,0xE10D):
    target=r[H]*256+r[L] if pc==0xE101 else r[D]*256+r[E]
    value=10 if pc==0xE101 else r[A]
    assert owned and target==expected[1]
    assert (m[target],value)==((13,10) if pc==0xE101 else (10,13))
    observed.append((pc,target,value))
   if 0xE0C5<=pc<0xE124:own+=1
   trace.before(m,pc,r[15]);s.run();trace.after(r[15])
   if inspect_stores and pc in (0xE101,0xE10D):assert m[target]==value
  else:raise AssertionError(('instruction_limit',selector,owned,index,width,height,origin))
  trace.finish(r[15]);assert own==(47 if owned else 29)+int(selector==1)+2*int(bool(owned) and index==6)
  costs.append(trace.m1);own_costs.add(own)
  actual=(r[H]*256+r[L],r[D]*256+r[E],r[2]*256+r[3],r[A],r[F],r[16],r[17],m[0x6320],m[0x6321])
  assert actual==expected,(selector,owned,index,width,height,origin,actual,expected)
  assert m[0x4000:0x5B00]==screen and m[0xC000:]==expected_bank and r[18:24]==initial[18:24] and r[8:12]==initial[8:12] and r[SP]==0x8000;cases+=1
  hl,de,bc,a,f,alt_a,alt_f,_,_=expected;wanted=before.copy();wanted[:8]=[a,f,bc>>8,bc&255,de>>8,de&255,hl>>8,hl&255]
  wanted[SP]=0x8000;wanted[15]=(seed&128)|((seed+trace.m1)&127);wanted[16:18]=[alt_a,alt_f];wanted[24]=0x3FFF
  assert all(r[offset]==wanted[offset] for offset in range(len(r)) if offset!=25)
  if inspect_stores:
   if owned:
    assert observed==[(0xE101,expected[1],10),(0xE10D,expected[1],13)]
    target_counts[selector==1,index,expected[1]]+=1;store_cases+=1
   else:assert observed==[]
 for selector in (0,1,2,255):
  for owned in (0,1,255):
   for index in range(4 if selector==1 else (7 if owned else 6)):
    for width,height,origin in ((128,96,(4,6)),(64,32,(0,0)),(224,160,(6,3)),(32,13,(0,0)),(80,24,(0,0)),(160,80,(248,184))):execute(selector,owned,index,width,height,origin)
 for selector in range(256):
  owned=selector&1;index=selector%(4 if selector==1 else (7 if owned else 6));execute(selector,owned,index,168,80,(5,3))
 report=dict(passed=True,cases=cases,independent_glyphs=glyphs,karen_owned_cases=karen,all_selectors=True,zero_and_two_nonzero_owned_flags=True,real_header_body_and_glyphs=True,whole_bitmap_and_attributes_compared=True,entire_bank_compared=True,temporary_record_end_restored=True,byte_cursor_row_count_checked=True,irq_executed=False,native_execution=False,assembly_executed=False)
 assert seeds==set(range(256))
 report.update(all_registers_except_T_checked=True,all_initial_R_values=True,every_instruction_R_checked=True,
  immutable_opcodes_and_prefixes_checked=True,mutable_immediate_operands_not_checked_each_step=True,
  own_M1_market='29+(selector==1)',own_M1_owned='47+(selector==1)+2*(index==6)',
  own_M1_observed=sorted(own_costs),full_M1_observed=dict(min=min(costs),max=max(costs)),
  R_bit7_and_varied_I_IM_IFF_preserved=True,independent_whole_text_M1_oracle=False)
 name='PreviewPricesVerification'
 if inspect_stores:
  from hashlib import sha256
  from PreviewModelGroups import records
  disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
  manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
  assert sha256(disk).hexdigest()==manifest['sha256']
  entries={row['slot']:row for row in manifest['entries']};entry=entries[6]
  assert len(raw)==((entry['length']+255)//256)*256
  assert raw==disk[entry['offset']:entry['offset']+len(raw)]
  checked=[]
  for region in flow:
   if region['name']!='D3D':continue
   for row in region['instructions']:
    if not 0xE0C5<=row['address']<0xE124:continue
    code=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
    assert disk[offset:offset+len(code)]==code
    checked.append(row)
  assert next(row['operation'] for row in checked if row['address']==0xE101)=='LD (HL),#0A'
  assert next(row['operation'] for row in checked if row['address']==0xE10D)=='LD (DE),A'
  # Чтение всех различных физических потоков граней по исходным 22 указателям моделей.
  streams={records(raw,offset)['terminator']+1 for offset in range(0,44,2)};headers={}
  for start in streams:
   position=start
   while raw[position-0xC000]:
    header=raw[position-0xC000];count=header&15;assert count
    headers[position]=header;position+=count+1
  assert len(headers)==223
  targets={target for skimmer,index,target in target_counts}
  assert not targets&set(headers)
  report.update(original_disk_sha256=manifest['sha256'],original_price_instructions_physically_checked=len(checked),
   owned_cases_with_two_indirect_stores=store_cases,market_cases_without_indirect_stores=cases-store_cases,
   temporary_store_pc=0xE101,restore_store_pc=0xE10D,
   temporary_CR_to_LF_and_restore_to_CR_checked=True,
   targets=[dict(skimmer=skimmer,index=index,address=target,cases=count)
            for (skimmer,index,target),count in sorted(target_counts.items())],
   distinct_target_addresses=sorted(targets),original_primitive_headers_checked=len(headers),
   target_intersection_with_original_primitive_headers=[],
   arbitrary_index_values_or_all_external_writers_proved=False)
  name='PreviewPriceSeparatorTargetsVerification'
 (ROOT/('Tools/Disasm/Reports/'+name+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))
 return report


def inspect_separator_domain():
 """Область двух собственных записей при контрактах печати, без зависимости от геометрии окна."""
 import hashlib,re
 from skoolkit.simutils import PC
 from PreviewPriceOracle import after_cr
 _,_,banks=make_context()
 raw=payload(6);memory=bytearray(65536)
 memory[0x4000:0x8000]=bytes(banks[5]);memory[0x8000:0xC000]=bytes(banks[2])
 memory[0xC000:0xC000+len(raw)]=raw;memory[0x7FFE:0x8000]=bytes([255,63])
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes();digest=hashlib.sha256(disk).hexdigest()
 assert len(disk)==655360 and digest=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
 header=disk[96:112];base=(header[15]*16+header[14])*256
 assert raw==disk[base:base+header[13]*256]
 # Проверка физического ценового блока по текущим исходным DB, до временной замены Karen.
 source=ROOT/'Source/D3D/Data/PreviewPrices.asm';values=[]
 for line in source.read_text(encoding='utf-8').splitlines():
  statement=line.split(';',1)[0]
  if re.search(r'\bDB\b',statement):values.extend(int(x,16) for x in re.findall(r'#([0-9A-F]{2})\b',statement))
 assert len(values)==0xBA and bytes(values)==raw[0xE40:0xEFA]
 # Проверка настоящего кода поиска и передачи DE, включая фиксированную станционную копию.
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 functions=json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes())
 selected={}
 for name,region_name in (('DrawPreviewPrices','D3D'),('SkipCrRecords','Station'),
                          ('SkipLfRecords','Station'),('PrintAfterCR','Station'),('PrintText','Station')):
  owner,=[f for f in functions if f['region']==region_name and f['name']==name]
  region=next(r for r in flow if r['name']==region_name)
  code={r['address']:r for r in region['instructions'] if r['slot']==owner['slot'] and owner['offset']<=r['offset']<owner['end_offset']}
  for pc,row in code.items():
   h=disk[row['slot']*16:(row['slot']+1)*16];start=(h[15]*16+h[14])*256+row['offset'];data=bytes.fromhex(row['hex'])
   assert disk[start:start+len(data)]==data and memory[pc:pc+len(data)]==data
  selected[name]=code
 own=selected['DrawPreviewPrices']
 certificate={0xE0C5:'PUSH HL',0xE0C6:'PUSH AF',0xE0C9:'LD (#CE8C),A',
  0xE0D5:'CALL #BD08',0xE0DE:'POP AF',0xE0DF:'DEC A',0xE0E0:'LD HL,#CE40',
  0xE0E3:'JR NZ,#E0E8',0xE0E5:'LD HL,#CE99',0xE0E8:'POP AF',0xE0E9:'OR A',
  0xE0EA:'JR Z,#E110',0xE0ED:"EX AF,AF'",0xE0EE:'LD C,A',0xE0F1:'CP #06',
  0xE0F3:'JR NZ,#E0FA',0xE0F7:'LD (#CE8C),A',0xE0FA:'LD A,C',0xE0FB:'INC A',
  0xE0FC:'CALL #A380',0xE0FF:'DEC HL',0xE101:'LD (HL),#0A',0xE103:'EX DE,HL',
  0xE109:'CALL #A36E',0xE10D:'LD (DE),A'}
 assert all(own[pc]['operation']==operation for pc,operation in certificate.items())
 assert [r['operation'] for r in selected['PrintAfterCR'].values()]==['CALL #A380','JP #BD08']
 assert selected['SkipLfRecords'][0xA398]['operation']=='CPIR'
 simulator=Simulator(memory);cases=total_steps=maximum_scan=0;targets=[]
 # Расчёт полного множества адресов для обоих видов таблиц и всех разрешённых собственных индексов.
 for skimmer,count in ((False,7),(True,4)):
  table=0xCE99 if skimmer else 0xCE40
  for index in range(count):
   memory[0xCE8C]=13 if index==6 else 10
   end=after_cr(memory,table,index+2)-1
   scan=end-table+1
   assert end<0xCEFA and scan<0xFF00 and memory[end]==13
   targets.append(dict(skimmer=skimmer,index=index,target=end,bytes_scanned=scan))
   # Проверка исходного CPIR для всех младших байтов первого лимита BC, без подмены поиска.
   for low in range(256):
    bc=(255-low)*256+low
    r=simulator.registers
    r[:]=get_registers({'SP':0x7FFE,'HL':table,'DE':0x5AA5,'BC':bc,
                       'AF':(index+1)*256+(low^0xA5)},None,False)
    r[PC]=0xA380;reads=0
    for steps in range(1024):
     if r[PC]==0x3FFF:break
     if r[PC]==0xA398:reads+=1
     simulator.run()
    else:raise AssertionError(('Поиск не вернулся',skimmer,index,low))
    assert r[H]*256+r[L]==end+1 and r[D]*256+r[E]==0x5AA5
    assert r[2]*256+r[3]==bc and r[SP]==0x8000 and reads==scan
    maximum_scan=max(maximum_scan,reads);total_steps+=steps;cases+=1
 unique=sorted({r['target'] for r in targets})
 observed=json.loads((ROOT/'Tools/Disasm/Reports/PreviewPriceSeparatorTargetsVerification.json').read_bytes())
 assert unique==observed['distinct_target_addresses']
 result=dict(passed=True,original_disk_sha256=digest,physical_price_bytes_checked=len(values),
  source='Source/D3D/Data/PreviewPrices.asm',own_instructions_checked=len(own),
  helper_instructions_physically_checked={name:len(code) for name,code in selected.items() if name!='DrawPreviewPrices'},
  certificate=[dict(pc=pc,operation=op) for pc,op in certificate.items()],
  targets=targets,distinct_target_addresses=unique,own_store_sites=[0xE101,0xE10D],
  real_SkipCrRecords_CPU_calls=cases,CPU_instructions=total_steps,
  maximum_search_bytes=maximum_scan,minimum_first_CPIR_limit=0xFF00,
  all_first_limit_C_values_checked=True,scan_has_no_counter_exhaustion_or_address_wrap=True,
  assumptions=['Неизменённые исходные ценовые байты, кроме штатной границы Karen и временного конца',
               'Собственный индекс корабля 0..6, скиммера 0..3, только селектор 1 выбирает скиммеры',
               'PrintText заголовка сохраняет альтернативный AF, PrintAfterCR тела сохраняет DE',
               'Печать и CPU-стек не меняют ценовой блок и собственные инструкции, IRQ не вмешиваются'],
  conclusion='Обе собственные записи направлены в один из десяти указанных адресов, независимо от геометрии печати при соблюдении контрактов',
  limitations=['Печать и полный DrawPreviewPrices в этой серии не исполняются, используется их доказанный контракт сохранения регистров',
               'Превышение допустимого индекса, сторонние писатели и полный нативный игровой путь не охвачены',
               'Не доказывается завершение печати при произвольной геометрии окна',
               'Сборка и аппаратные IRQ не выполнялись'])
 (ROOT/'Tools/Disasm/Reports/PreviewPriceSeparatorDomainInspection.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 return result


if __name__=='__main__':main()
