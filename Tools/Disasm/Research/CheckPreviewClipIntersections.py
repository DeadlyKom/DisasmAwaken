"""Четыре пересечения D3D, полные и кэшированные входы, реальные произведение и деление.

Документация: ../../../Docs/PreviewClipIntersections.md#r-полного-и-кэшированного-пересечения
"""
from pathlib import Path
import json,random,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers
from Analyze import payload
from CheckPreviewCoordinateMultiply import Memory
from PreviewFaceProductOracle import product,signed
from CheckSignedDivision import expected as divide
from CheckSignedMultiply import sbc16_flags
from PreviewEdgeRasterOracle import column_context
from PackedRefreshTrace import PackedRefreshTrace
from CheckPreviewClipBounds import reference_patch
from collections import Counter
ITEMS=((0,0xE664,0xC2DC,0xC2DE),(1,0xE6AF,0xC2EA,0xC2EC),(2,0xE6FA,0xC2EE,0xC2FA),(3,0xE757,0xC2FC,0xC2FE))


def check_ff_column_projection():
 """FF в Top/Bottom и полный диспетчер для двух подготовленных треугольников."""
 from hashlib import sha256
 from skoolkit.simutils import PC,SP
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 owner=next(row for row in manifest['entries'] if row['slot']==6)
 raw=disk[owner['offset']:owner['offset']+owner['length']]
 memory=bytearray(65536);memory[0xC000:0xC000+len(raw)]=raw
 cpu=Simulator(memory)
 initial=get_registers({'SP':0xBFFE,'HL':0x1357,'DE':0,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A},None,False)
 memory[0xBFFE:0xC000]=b'\xff\x3f';cpu.registers[:]=initial;cpu.registers[6:8]=[71,111]
 cpu.run(start=0xE011,stop=0x3FFF)
 baseline=bytes(memory)
 flow_raw=(ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
 flow=next(group['instructions'] for group in json.loads(flow_raw) if group['name']=='D3D')
 after_division={row['address']+3 for row in flow
                 if 0xE664<=row['address']<0xE6FA and row['operation']=='CALL #EA01'}
 assert len(after_division)==2
 for row in flow:
  code=bytes.fromhex(row['hex'])
  assert raw[row['offset']:row['offset']+len(code)]==code
 profiles=[]
 for name,entry,cache,row_boundary in (('Top',0xE664,0xC2DC,0),('Bottom',0xE6AF,0xC2EA,71)):
  points=((254,row_boundary-1),(256,row_boundary+1))
  encoded=[b''.join((value&65535).to_bytes(2,'little') for value in point)+b'\x00' for point in points]
  for cached in (False,True):
   memory[:]=baseline
   memory[0xC22C:0xC231],memory[0xC23C:0xC241]=encoded
   if cached:memory[cache:cache+4]=(2).to_bytes(4,'little')
   memory[0xC22B]=0;cpu.registers[:]=initial;cpu.registers[PC]=entry+3*cached
   quotient_checks=denominator_checks=0
   for steps in range(10000):
    pc=cpu.registers[PC]
    if pc==0x3FFF:break
    if pc==0xEA01:
     assert cpu.registers[4]*256+cpu.registers[5]==2
     number=((cpu.registers[6]*256+cpu.registers[7])<<16)|(cpu.registers[0]<<8)|cpu.registers[16]
     assert number==2;denominator_checks+=1
    if pc in after_division:
     assert cpu.registers[6]*256+cpu.registers[7]==1;quotient_checks+=1
    cpu.run()
   else:raise AssertionError('Пересечение не вернулось')
   assert denominator_checks==quotient_checks==1
   assert int.from_bytes(memory[cache:cache+4],'little')==2
   assert memory[0xC22B]==2 and list(memory[0xC800:0xC802])==[255,row_boundary]
   assert memory[0xC22C:0xC231]==encoded[0] and memory[0xC23C:0xC241]==encoded[1]
   assert cpu.registers[SP]==0xC000
   profiles.append(dict(boundary=name,cached_entry=cached,entry=entry+3*cached,
    input_points_column_row=points,numerator=2,denominator=2,quotient=1,
    projected_word_before_byte_store=255,output_pair=[255,row_boundary],instructions=steps,
    normal_return_and_input_points_preserved=True))
 # Классификатор и диспетчер исполняются с отдельными входными рамками, память между ними сохраняется.
 memory[:]=baseline
 vertices=((254,-1),(256,1),(50,30))
 for index,point in enumerate(vertices):
  memory[0xC600+5*index:0xC605+5*index]=b''.join((v&65535).to_bytes(2,'little') for v in point)+b'\x00'
 memory[0xD90D]=19;cpu.registers[:]=initial;cpu.run(start=0xDF46,stop=0x3FFF)
 outcodes=[memory[0xC604+5*index] for index in range(3)]
 assert outcodes==[0x69,0xE1,0xF0]
 memory[0xB000:0xB003]=b'\x00\x05\x0a'
 cpu.registers[:]=initial;cpu.registers[6:8]=[0xB0,0];cpu.registers[2]=3;cpu.registers[PC]=0xE171
 hits={address:0 for address in (0xE664,0xE667,0xE6AF,0xE6B2,0xE6FA,0xE6FD,0xE757,0xE75A)}
 for steps in range(10000):
  pc=cpu.registers[PC]
  if pc==0x3FFF:break
  if pc in hits:hits[pc]+=1
  cpu.run()
 else:raise AssertionError('Диспетчер не вернулся')
 # Независимое пересечение двух рёбер с колонкой 111 и включение внутренней точки.
 expected=[111,30+((-31*61)//204),111,1+((29*145)//206),50,30]
 assert expected==[111,20,111,21,50,30]
 assert memory[0xC22B]==6 and list(memory[0xC800:0xC806])==expected
 assert all(hits[address]==0 for address in (0xE664,0xE667,0xE6AF,0xE6B2,0xE6FA,0xE6FD))
 assert hits[0xE757]==1 and hits[0xE75A]==2 and cpu.registers[SP]==0xC000
 # Контрпример полного обхода с проверкой области каждого настоящего деления.
 from CheckClipGeometry import classify as reference_classify
 from CheckPreviewClipCaseSemantics import expected as reference_case
 decision_bytes=(ROOT/'Tools/Disasm/Reports/PreviewClipDecisionPaths.json').read_bytes()
 decision_cases={(row['first'],row['second']):row for row in json.loads(decision_bytes)['cases']}
 wrapped_vertices=((-32512,-32512),(0,766),(50,30));profile=(111,71,112,72)
 wrapped_expected=[];wrapped_seen=0;reference_edges=[]
 for index,second in enumerate(wrapped_vertices):
  first=wrapped_vertices[index-1];a,b=reference_classify(first,profile),reference_classify(second,profile)
  appended,wrapped_seen,exit_kind,path_index=reference_case(decision_cases[a,b],first,second,wrapped_seen,0,profile)
  assert exit_kind=='normal'
  wrapped_expected.extend(value for point in appended for value in point)
  reference_edges.append(dict(first=first,second=second,side_codes=[a,b],selected_path=path_index,appended_points=appended))
 assert wrapped_expected==[19,0,255,0,184,71,47,71,50,30] and wrapped_seen==8
 memory[:]=baseline
 for index,point in enumerate(wrapped_vertices):
  memory[0xC600+5*index:0xC605+5*index]=b''.join((v&65535).to_bytes(2,'little') for v in point)+b'\x00'
 memory[0xD90D]=19;cpu.registers[:]=initial;cpu.run(start=0xDF46,stop=0x3FFF)
 wrapped_codes=[memory[0xC604+5*index] for index in range(3)]
 assert wrapped_codes==[0x5A,0xB4,0xF0]
 memory[0xB000:0xB003]=b'\x00\x05\x0a';cpu.registers[:]=initial
 cpu.registers[6:8]=[0xB0,0];cpu.registers[2]=3;cpu.registers[PC]=0xE171
 after_all_division={row['address']+3 for row in flow
                     if 0xE664<=row['address']<0xE7B4 and row['operation']=='CALL #EA01'}
 assert len(after_all_division)==4
 wrapped_divisions=[]
 for wrapped_steps in range(10000):
  pc=cpu.registers[PC];r=cpu.registers
  if pc==0x3FFF:break
  if pc==0xEA01:
   number=((r[6]*256+r[7])<<16)|(r[0]<<8)|r[16]
   denominator=signed(r[4]*256+r[5]);negative=bool(number&0x80000000)
   unsigned=(number^0xFFFFFFFF) if negative else number
   assert denominator and unsigned<abs(denominator)*65536
   magnitude=unsigned//abs(denominator)
   quotient=magnitude^(65535 if negative!=(denominator<0) else 0)
   return_pc=int.from_bytes(memory[r[SP]:r[SP]+2],'little');assert return_pc in after_all_division
   wrapped_divisions.append(dict(numerator_raw=number,numerator_signed=number-(1<<32) if negative else number,
    denominator=denominator,unsigned_quotient_magnitude=magnitude,expected_quotient_word=quotient,return_pc=return_pc))
  if pc in after_all_division:
   last=wrapped_divisions[-1];assert last['return_pc']==pc
   assert r[6]*256+r[7]==last['expected_quotient_word']
  if pc-5 in after_all_division:
   last=wrapped_divisions[-1];assert last['return_pc']==pc-5
   origin=r[4]*256+r[5];coordinate=r[6]*256+r[7]
   assert coordinate==(origin+last['expected_quotient_word'])&65535
   last.update(origin_word=origin,computed_coordinate_word=coordinate)
  cpu.run()
 else:raise AssertionError('Полный обход с оборачиванием не вернулся')
 assert memory[0xC22B]==10 and list(memory[0xC800:0xC80A])==wrapped_expected
 assert memory[0xC24F]==wrapped_seen and memory[0xC250]==0
 assert cpu.registers[0]==10 and not cpu.registers[1]&1 and cpu.registers[SP]==0xC000
 ff_division=next(row for row in wrapped_divisions if row.get('computed_coordinate_word')==255)
 assert (ff_division['numerator_signed'],ff_division['denominator'],ff_division['unsigned_quotient_magnitude'],
         ff_division['expected_quotient_word'],ff_division['origin_word'])==(1057030144,-32258,32768,32767,33024)
 result=dict(passed=True,original_disk_sha256=manifest['sha256'],D3D_sha256=sha256(raw).hexdigest(),
  control_flow_sha256=sha256(flow_raw).hexdigest(),upper_parameters_H_L=[71,111],lower_parameters_D_E=[0,0],
  helper_profiles=profiles,local_helpers_can_preserve_FF_with_non_FF_maximum=True,
  complete_triangle=dict(input_vertices_column_row=vertices,classifier_outcodes=outcodes,
   classifier_entry=0xDF46,polygon_dispatch_entry=0xE171,output_bytes=expected,
   intersection_entry_hits=[dict(address=a,hits=n) for a,n in hits.items()],
   output_has_no_FF=True,ordinary_return=True),
  wrapped_triangle=dict(input_vertices_column_row=wrapped_vertices,classifier_outcodes=wrapped_codes,
   output_bytes=wrapped_expected,ByteCount=10,Carry=0,SeenFlags=wrapped_seen,instructions=wrapped_steps,
   reference_edges=reference_edges,division_calls=wrapped_divisions,
   reference_case_paths_sha256=sha256(decision_bytes).hexdigest(),
   unsigned_word_division_guards_checked_at_every_actual_call=True,
   accepted_contour_contains_FF_column=True,all_coordinate_pairs_within_window=False),
  non_FF_limits_do_not_guarantee_no_FF_in_accepted_dispatch_output=True,
  explicit_points_not_an_original_model_trace=True,entry_register_frames_reset_between_stages=True,
  no_FF_in_all_accepted_game_contours_proved=False,IRQ_executed=False,assembly_executed=False,native_execution=False)
 (ROOT/'Tools/Disasm/Reports/PreviewClipFFColumnProjectionVerification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
 return result


def main():
 raw=payload(6);m=Memory([0]*65536);m[0xC000:0xC000+len(raw)]=raw;m[0x7FFE:0x8000]=[255,63];s=Simulator(m)
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 rng=random.Random(0xE664);cases=full=wrapped=extremes=0;offsets=(0,2,126,127,254,255)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
 code=[i for region in flow if region['name']=='D3D' for i in region['instructions']
       if 0xE5E8<=i['address']<0xE7B4 or 0xE869<=i['address']<0xEAB6]
 original={row['address']:bytes.fromhex(row['hex']) for row in code}
 for address,instruction in original.items():assert raw[address-0xC000:address-0xC000+len(instruction)]==instruction
 refresh=PackedRefreshTrace(code,0);entries=Counter();refresh_seeds={};m1_bounds={};total_m1=0
 for profile in range(256):
  min_col=profile;min_row=(profile*37)&255;max_col=255-profile;max_row=(profile*53)&255
  # Настройка исходным E011, H и D строки, L и E колонки, порядок пределов не исправляется.
  m.recording=False;s.registers[:]=initial;r=s.registers;r[6]=max_row;r[7]=max_col;r[4]=min_row;r[5]=min_col;s.run(start=0xE011,stop=0x3FFF)
  # Обновление ожидаемых операндов по независимой формуле настоящей настройки.
  patches=reference_patch(max_row,max_col,min_row,min_col)
  for address,instruction in original.items():
   expected_code=bytes(patches.get(address+offset,value) for offset,value in enumerate(instruction))
   assert bytes(m[address:address+len(instruction)])==expected_code
   refresh.instructions[address]=expected_code
  for kind,entry,low_addr,high_addr in ITEMS:
   boundary=(min_row,max_row,min_col,max_col)[kind]
   fixtures=[tuple(rng.randrange(-600,601)&65535 for _ in range(4)) for _ in range(128)]
   fixtures += [(0x8000 if kind<3 else 0x80FF,511 if kind==1 else 256,0 if kind<2 else 1000,1000 if kind<2 else 0),(0,0,1,1),(0,0,65535,65535),(1,191,255,192),(255,256,0,257),(256,511,255,510)]
   for index,(c0,r0,c1,r1) in enumerate(fixtures):
    a=((r0-boundary)&65535) if kind<2 else ((r0-r1)&65535)
    b=((c0-c1)&65535) if kind<2 else ((c0-boundary)&65535)
    denword=((r1-r0)&65535) if kind<2 else ((c1-c0)&65535)
    if not denword:continue
    multiplied=product(a,b,initial_bc=boundary if kind<2 else r1);number=multiplied['result'];number=number-(1<<32) if number&(1<<31) else number
    unsigned=~(number&0xFFFFFFFF)&0xFFFFFFFF if number<0 else number;denominator=signed(denword)
    if unsigned>=abs(denominator)*65536:continue
    denominator_flags=sbc16_flags(r1 if kind<2 else c1,r0 if kind<2 else c0,0);origin=c0 if kind<2 else r0
    first=c0.to_bytes(2,'little')+r0.to_bytes(2,'little')+b'\xA7';second=c1.to_bytes(2,'little')+r1.to_bytes(2,'little')+b'\x5A'
    for cached in (False,True):
     cursor=offsets[index%6];pre_flags=(0x5C|(index&1)) if cached else multiplied['af'][1]
     bc_before=0x36C9 if cached else multiplied['bc'];ix_before=0x2468 if cached else multiplied['ix']
     quotient,_,alt_flags,bc,_,ix=divide(number,denominator,denominator_flags&1,pre_flags&1,bc_before)
     coordinate=(quotient+origin)&65535;negative=bool(coordinate&32768);low=coordinate&255
     if kind<2:
      projected=min_col if negative else max_col if coordinate>>8 else low;pair=(projected,boundary);carry=0;de=origin if negative else (origin&0xFF00)|projected
     else:
      normal=not negative and low<192;projected=low if normal else min_row if negative else max_row;pair=(boundary,projected);carry=int(normal);de=(projected<<8)|(origin&255) if normal else origin
      wrapped+=normal and coordinate>=256
     m.recording=False;m[0xC22C:0xC231]=first;m[0xC23C:0xC241]=second;m[0xC22B]=cursor;m[0xC7FF:0xC901]=[0xA7]*258
     m[0xC2DC:0xC300]=[0xA7]*36
     if cached:
      value=multiplied['result'];m[low_addr:low_addr+2]=[value&255,(value>>8)&255];m[high_addr:high_addr+2]=[(value>>16)&255,value>>24]
     s.registers[:]=initial;r=s.registers;r[1]=0x5C|(index&1);root=entry+3 if cached else entry
     serial=entries[root];entries[root]+=1;r[14]=serial&255;r[15]=(serial*73)&255;r[26]=serial&1;r[27]=serial%3
     system=(r[14],r[26],r[27]);refresh_seeds.setdefault(root,set()).add(r[15]);refresh.initial_r=r[15]
     refresh.m1=refresh.steps=0;refresh.prefix_counts.clear();r[24]=root;multiplies=divisions=0;projection_m1=producer_m1=0
     m.recording=True;m.writes=[]
     for _ in range(1024):
      if r[24]==0x3FFF:break
      multiplies+=r[24]==0xE869;divisions+=r[24]==0xEA01
      refresh.before(m,r[24],r[15])
      if r[24]<0xE664:producer_m1+=refresh.increment
      elif r[24]<0xE7B4:projection_m1+=refresh.increment
      s.run();refresh.after(r[15])
     else:raise AssertionError(('intersection instruction limit',kind,index,cached))
     refresh.finish(r[15]);assert multiplies==int(not cached) and divisions==1
     # Расчёт собственного пути из независимой итоговой координаты до байтового насыщения.
     own=31 if not negative and coordinate>>8 else 29
     if kind>=2:own=28 if negative else 32 if normal else 31
     assert projection_m1==own+int(not cached) and producer_m1==17*int(not cached)
     assert (r[14],r[26],r[27])==system
     bounds=m1_bounds.setdefault(hex(root),[refresh.m1,refresh.m1]);bounds[0]=min(bounds[0],refresh.m1);bounds[1]=max(bounds[1],refresh.m1)
     total_m1+=refresh.m1
     expected=bytearray([0xA7]*256);expected[cursor]=pair[0];expected[(cursor+1)&255]=pair[1];next_cursor=(cursor+2)&255
     assert bytes(m[0xC800:0xC900])==expected and m[0xC7FF]==m[0xC900]==0xA7,(profile,kind,index,cached,pair,coordinate)
     assert tuple(r[:8])==(next_cursor,column_context(next_cursor,1,carry),bc>>8,bc&255,de>>8,de&255,0xC8,next_cursor)
     assert r[8]*256+r[9]==(ix_before&0xFF00)|(ix&255) and tuple(r[16:18])==(quotient&255,alt_flags)
     assert r[10:12]==initial[10:12] and r[12]==0x8000 and r[18:24]==initial[18:24]
     assert bytes(m[0xC22C:0xC231])==first and bytes(m[0xC23C:0xC241])==second and m[0xC22B]==next_cursor
     value=multiplied['result'];assert m[low_addr]+256*m[low_addr+1]+65536*(m[high_addr]+256*m[high_addr+1])==value
     allowed={0xC22B,0xC800+cursor,0xC800+((cursor+1)&255),*range(0x7FFC if cached else 0x7FF8,0x7FFE)}
     if not cached:allowed.update((low_addr,low_addr+1,high_addr,high_addr+1))
     assert {p for p,v in m.writes}==allowed and len(m.writes)==(5 if cached else 15)
     cases+=1;full+=not cached;extremes+=multiplied['extreme_multiplier_lost']
 report=dict(passed=True,cases=cases,full_entry_cases=full,cached_entry_cases=cases-full,positive_high_row_low_byte_preserved_cases=wrapped,propagated_second_8000_cases=extremes,configured_profiles=256,real_configurer_multiply_and_division=True,zero_denominator_and_quotient_overflow_excluded=True,unordered_limits_preserved=True,all_six_cursor_positions=list(offsets),exact_main_alternate_and_index_context=True,entire_output_page_and_guard_bytes_checked=True,exact_stack_and_cache_write_addresses_and_count=True,input_points_preserved=True,irq_executed=False,native_execution=False,assembly_executed=False)
 assert all(values==set(range(256)) for values in refresh_seeds.values()) and len(entries)==8
 report.update(full_M1_and_each_R_step_checked=True,all_256_R_values_per_entry=True,
  R_bit7_and_I_IM_IFF_preserved=True,original_opcodes_with_independently_configured_operands_checked=True,
  exactly_one_division_and_expected_multiply_per_call=True,entries=dict(entries),
  independent_own_projection_M1_checked=True,FromProduct_own_M1_horizontal=[29,31],
  FromProduct_own_M1_vertical=[28,31,32],full_entry_setup_extra_M1_without_multiply=18,
  full_M1_bounds_by_entry=m1_bounds,total_M1=total_m1,
  independent_whole_intersection_M1_oracle=False,R_full_joint_input_product=False)
 (ROOT/'Tools/Disasm/Reports/PreviewClipIntersectionsVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
