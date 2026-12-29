"""Исходная нормализация указателя второго списка, подсчёт и байтовые смещения порядка."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,PC,SP
from CheckRowHighlight import make_context
from CheckMatrixKey import add_flags
from PackedRefreshTrace import PackedRefreshTrace


class BackwardReadMemory(bytearray):
    def __getitem__(self, address):
        if isinstance(address, int) and self.registers[PC] == 0xCA01 and address < 0xC000:
            self.reads.append(address)
        return super().__getitem__(address)


def check_empty_route(station, source, initial, refresh):
    memory = BackwardReadMemory(65536)
    memory[0x6000:0x6000 + len(station)] = station
    memory[0xC000:0xC000 + len(source)] = source
    memory[0x7FFE:0x8000] = b'\xFF\x3F'
    memory[0x6309:0x630B] = b'\x3D\x99'
    assert memory[0x9970:0x997B] == b'\x22' + bytes(10)
    original_prefix = list(range(0x993D, 0x9905, -5))
    extended_prefix = [0x9901, 0x98FC, 0x98F7, 0x98F2]
    assert bytes(station[address - 0x6000] for address in original_prefix) == bytes((0xFF,)) * 11 + b'\x64'
    assert bytes(station[address - 0x6000] for address in extended_prefix) == b'\xFF\xFF\xFF\x00'
    sim = Simulator(memory)
    memory.registers = sim.registers
    for counter in range(256):
        memory[0x9906] = counter
        memory[0x9970] = 0x22
        memory.reads = []
        sim.registers[:] = initial
        r=sim.registers;seed=counter;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[PC]=0xC9FB;before=r.copy()
        refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear()
        # Проверка реального пустого пути, все чтения до счётчика и за ним остаются наблюдаемыми.
        for _ in range(500):
            if r[PC]==0x3FFF:break
            refresh.before(memory,r[PC],r[15]);sim.run();refresh.after(r[15])
        else:raise AssertionError('Не завершён исходный пустой путь')
        count=133 if counter<0x7F else 153 if counter==255 else 154
        refresh.finish(r[15]);assert refresh.m1==count and refresh.steps==count-1
        wanted=before.copy();wanted[:8]=[0,0x54,0,0xFB,0,5,0x99,0x74]
        wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+count)&127)
        assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25)
        assert memory.reads == original_prefix + (extended_prefix if counter >= 0x7F else [])
        assert memory[0x6309:0x630B] == b'\x3D\x99' and memory[0x9970:0x997B] == b'\x20' + bytes(10)
    return dict(cases=256, read_pc=0xCA01, original_counter=0x64,
                addresses_through_transition_counter=original_prefix,
                additional_addresses_for_counter_7F_through_FF=extended_prefix,
                resulting_cursor=0x993D, resulting_layout=0x20, resulting_count=0,
                every_instruction_R_and_original_bytes_checked=True,all_registers_except_T_checked=True,
                all_initial_R_values=True,R_bit7_and_varied_I_IM_IFF_preserved=True,
                M1_counter_00_7E=133,M1_counter_7F_FE=154,M1_counter_FF=153)


def main():
 station,source,banks=make_context();memory=bytearray(65536);memory[0x4000:0x8000]=bytes(banks[5]);memory[0x8000:0xC000]=bytes(banks[2]);memory[0xC000:0xC000+len(source)]=source
 sim=Simulator(memory);initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5C,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
 rows=[row for region in flow if region['name']=='Map' for row in region['instructions'] if 0xC9FB<=row['address']<0xCA45]
 for row in rows:
  code=bytes.fromhex(row['hex']);offset=row['address']-0xC000;assert bytes(source[offset:offset+len(code)])==code
 refresh=PackedRefreshTrace(rows,0);seeds=set();costs=set();clamps=set()
 cases=0
 fixtures=[]
 # Проверка каждого первого байта во всех десяти позициях и трёх положениях исходного курсора.
 for marker in range(256):
  for position in range(10):
   values=[255]*10;values[position]=marker
   for cursor in sorted({0,position,10}):fixtures.append((values,cursor,0xA5))
 # Проверка всех исходных служебных байтов и каждого количества 0..10.
 for layout in range(256):
  for count in range(11):fixtures.append(([0x38]*count+[255]*(10-count),10,layout))
 for values,cursor,layout in fixtures:
  table=bytearray([255]*50+[128])
  for i,value in enumerate(values):table[i*5]=value
  memory[0x9938:0x993D]=bytes(5);memory[0x993D:0x9970]=table
  memory[0x6309:0x630B]=(0x993D+cursor*5).to_bytes(2,'little');memory[0x9970]=layout;memory[0x9971:0x997B]=bytes([0xA7])*10
  expected_cursor=0x993D+cursor*5
  backward_ff=backward_negative=0
  while not 0<=memory[expected_cursor]<127:
   if memory[expected_cursor]==255:backward_ff+=1
   else:backward_negative+=1
   expected_cursor-=5
  clamped=expected_cursor<0x993D;expected_cursor=max(expected_cursor,0x993D);clamps.add(clamped)
  count=0;end=0
  for i,value in enumerate(values+[128]):
   if 127<=value<255:end=i;break
   if value!=255:count+=1
  memory[0x7FFE:0x8000]=bytes([255,63]);sim.registers[:]=initial;r=sim.registers
  seed=cases&255;r[15]=seed;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;r[PC]=0xC9FB;before=r.copy();seeds.add(seed)
  forward_ff=sum(value==255 for value in values[:end])
  m1=27+int(clamped)+5*backward_ff+6*backward_negative+5*forward_ff+7*count+(3+4*count if count else 0)
  refresh.initial_r=seed;refresh.m1=refresh.steps=0;refresh.prefix_counts.clear()
  # Проверка R всего обратного прохода, подсчёта и заполнения без подмены исходных инструкций.
  for _ in range(500):
   if r[PC]==0x3FFF:break
   refresh.before(memory,r[PC],r[15]);sim.run();refresh.after(r[15])
  else:raise AssertionError('Не завершено обновление порядка')
  refresh.finish(r[15]);assert refresh.m1==m1 and refresh.steps==m1-1,(values,cursor,layout,refresh.m1,m1)
  costs.add(m1)
  assert int.from_bytes(memory[0x6309:0x630B],'little')==expected_cursor and memory[0x9970]==((layout&240)|count)
  assert memory[0x9971:0x997B]==bytes([5*i for i in range(count)]+[0xA7]*(10-count))
  assert (r[D]*256+r[E],r[B],r[C],r[SP])==(5,0,0xFB,0x8000)
  assert (r[H]*256+r[L],r[A],r[F])==((0x9971+count,count*5,add_flags((count-1)*5,5)) if count else (0x993D+(end+1)*5,0,0x54)),(values,cursor,layout,count,end,r[H]*256+r[L],r[A],r[F])
  assert r[8:12]==initial[8:12] and r[16:24]==initial[16:24]
  out_hl,out_a,out_f=(0x9971+count,count*5,add_flags((count-1)*5,5)) if count else (0x993D+(end+1)*5,0,0x54)
  wanted=before.copy();wanted[:8]=[out_a,out_f,0,0xFB,0,5,out_hl>>8,out_hl&255]
  wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+m1)&127)
  assert all(r[i]==wanted[i] for i in range(len(r)) if i!=25);cases+=1
 report=dict(passed=True,cases=cases,method='original_secondary_point_cursor_count_and_order_all_markers_slots_layout_bytes',
  marker_7F_terminates_count_and_is_skipped_backward=True,empty_FF_skipped=True,
  order_is_dense_multiples_of_five_not_compacted_slot_offsets=True,
  backward_search_guard_explicit=True,empty_original_route=check_empty_route(station,source,initial,refresh),
  calls_stubbed=False,irq_executed=False,native_execution=False,assembly_executed=False)
 assert seeds==set(range(256)) and clamps=={False,True}
 report.update(all_registers_except_T_checked=True,all_initial_R_values=True,every_instruction_R_and_original_bytes_checked=True,
  full_R_formula_checked_all_main_cases=True,
  M1_formula='27+clamp+5*backward_FF+6*backward_negative+5*forward_FF+7*N+(3+4*N if N>0 else 0)',
  commands_formula='M1 - 1',observed_M1_range=[min(costs),max(costs)],
  R_bit7_and_varied_I_IM_IFF_preserved=True,empty_original_route_R_checked=True,interrupt_delivery_executed=False)
 (ROOT/'Tools/Disasm/Reports/SecondaryPointOrderVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


def inspect_layout_bit_origins():
 """Источники Layout и условие сохранения старшей тетрады при OR B.

 Документация: ../../../Docs/SecondaryPointOrder.md#источники-старших-битов-layout
 """
 import re
 from hashlib import sha256
 from ReferenceControlsBcdExact import or_flags
 reports=ROOT/'Tools/Disasm/Reports'
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 flow_bytes=(reports/'ControlFlow.json').read_bytes()
 writers=[];checked=0
 widths=dict(A=1,HL=2,DE=2,BC=2,SP=2,IX=2,IY=2)
 # Проверка абсолютных записей с учётом перекрытия соседним словом.
 for group in json.loads(flow_bytes):
  for row in group['instructions']:
   raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
   assert disk[offset:offset+len(raw)]==raw;checked+=1
   match=re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)',row['operation'])
   if match and any((int(match[1],16)+i)&65535==0x9970 for i in range(widths[match[2]])):
    writers.append(dict(region=group['name'],PC=row['address'],slot=row['slot'],
                        file_offset=row['offset'],operation=row['operation']))
 assert [(x['region'],x['PC']) for x in writers]==[('Map',0xCA34)]
 initial=[]
 snapshot_offsets = {4: 0x383B, **dict.fromkeys(range(11, 17), 0), 17: 0x3BBD, 18: 0x0FBD}
 for slot, snapshot_offset in snapshot_offsets.items():
  offset = snapshot_offset + 0x135
  physical_offset = entries[slot]['offset'] + offset
  order = disk[physical_offset:physical_offset + 11]
  value = 0 if slot == 15 else 0x22
  assert order == bytes([value]) + bytes(10)
  initial.append(dict(slot=slot,file_offset=offset,disk_offset=physical_offset,Layout=value,
                      high_bits=value&0xC0,initial_order=order[1:].hex()))
 flight_blocks = {}
 for slot in (17, 18):
  start = entries[slot]['offset'] + snapshot_offsets[slot]
  flight_blocks[slot] = disk[start:start + 512]
 assert len(flight_blocks[17]) == 512 and flight_blocks[17] == flight_blocks[18]
 code=[row for group in json.loads(flow_bytes) if group['name']=='Map'
       for row in group['instructions'] if 0xCA2E<=row['address']<0xCA37]
 assert [row['operation'] for row in code]==['LD A,(#9970)','AND #F0','OR B','LD (#9970),A']
 class Memory(bytearray):
  recording=False
  def __setitem__(self,address,value):
   if self.recording:
    assert isinstance(address,int)
    self.writes.append((address,value))
   super().__setitem__(address,value)
 memory=Memory(65536)
 for row in code:
  raw=bytes.fromhex(row['hex']);memory[row['address']:row['address']+len(raw)]=raw
 cpu=Simulator(memory)
 counts=(0,10,15,16,63,64,127,128,255);cases=0;examples=[]
 # Проверка исходного участка записи для всех прежних Layout и граничных значений счётчика.
 for layout in range(256):
  for count in counts:
   memory.recording=False;memory[0x9970]=layout
   seed=(layout*37+count)&255
   cpu.registers[:]=get_registers(dict(PC=0xCA2E,BC=(count<<8)|0xFB,AF=0xA5FF,R=seed,SP=0x7FFE),None,False)
   before=list(cpu.registers);memory.writes=[];memory.recording=True
   for row in code:
    assert cpu.registers[PC]==row['address'];cpu.run()
   memory.recording=False;r=cpu.registers;wanted=(layout&0xF0)|count
   assert (r[PC],r[A],r[F],memory[0x9970])==(0xCA37,wanted,or_flags(wanted),wanted)
   assert r[15]==(seed&128)|((seed+4)&127)
   assert all(r[index]==before[index] for index in (*range(2,15),*range(16,24),26,27))
   assert memory.writes==[(0x9970,wanted)]
   if layout==0:examples.append(dict(initial_Layout=layout,count=count,final_Layout=wanted))
   cases+=1
 # Полная арифметическая проверка необходимой и достаточной границы счётчика.
 for layout in range(256):
  for count in range(256):
   result=(layout&0xF0)|count
   assert (result&0xF0)==((layout&0xF0)|(count&0xF0))
   assert (result & 0xC0) == ((layout | count) & 0xC0)
   if count<16:assert result&0xF0==layout&0xF0
   elif layout==0:assert result&0xF0!=0
 result=dict(passed=True,method='Layout_original_absolute_stores_initial_copies_and_OR_counter_boundary',
  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
  original_instructions_checked=checked,absolute_store_writers=writers,initial_values=initial,
  identical_flight_state_blocks=dict(slots=[17,18], file_offsets=[snapshot_offsets[17],snapshot_offsets[18]],
                                     bytes=512, sha256=sha256(flight_blocks[17]).hexdigest()),
  initial_bits_7_6_are_zero=True,CPU_cases=cases,tested_counts=list(counts),zero_Layout_examples=examples,
  all_Layout_and_count_arithmetic_pairs=65536,original_store_instructions=len(code),
  exact_single_RAM_write_and_registers_except_T_checked=True,
  original_count_not_masked_to_nibble=True,normal_capacity=10,
  high_nibble_preserved_if_count_below_16=True,
  high_bits_cannot_be_cleared_by_this_store=True,
  full_count_loop_and_native_origin_of_large_counts_executed=False,
  indirect_block_and_stack_writers_exhausted=False,global_high_bit_purpose_proved=False,
  IRQ_executed=False,assembly_executed=False,native_execution=False)
 (reports/'StoredMapOrderLayoutOriginsInspection.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,instructions=checked,absolute_writers=len(writers),CPU_cases=cases)))
 return result


def check_overcapacity_count_prefix(*, finish_order=False):
 """Полный исходный подсчёт до записи Layout на подготовленных длинных списках.

 Документация: ../../../Docs/SecondaryPointOrder.md#подсчёт-за-пределами-штатной-ёмкости
 """
 from hashlib import sha256
 from ReferenceControlsBcdExact import or_flags
 if finish_order:check_overcapacity_count_prefix()
 else:inspect_layout_bit_origins()
 reports=ROOT/'Tools/Disasm/Reports'
 dependency=(reports/'StoredMapOrderLayoutOriginsInspection.json').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 station=disk[entries[4]['offset']:entries[4]['offset']+entries[4]['length']]
 karta=disk[entries[7]['offset']:entries[7]['offset']+entries[7]['length']]
 assert len(station)==0xA000 and len(karta)<=0x4000
 flow_bytes=(reports/'ControlFlow.json').read_bytes()
 code={row['address']:row for group in json.loads(flow_bytes) if group['name']=='Map'
       for row in group['instructions'] if 0xC9FB<=row['address']<0xCA45}
 auxiliary_code={row['address']:row for group in json.loads(flow_bytes) if group['name']=='Map'
                 for row in group['instructions'] if 0xC0F9<=row['address']<0xC124}
 for row in (*code.values(),*auxiliary_code.values()):
  raw=bytes.fromhex(row['hex']);offset=entries[7]['offset']+row['offset']
  assert row['slot']==7 and disk[offset:offset+len(raw)]==raw
 class Memory(bytearray):
  recording=False
  auxiliary_recording=False
  def __getitem__(self,address):
   if self.auxiliary_recording:
    assert isinstance(address,int)
    self.auxiliary_reads.append(address)
   return super().__getitem__(address)
  def __setitem__(self,address,value):
   if self.recording:
    assert isinstance(address,int)
    self.writes.append((address,value))
   super().__setitem__(address,value)
 counts=((0,1,10,11,15,16,50,51,52,53,54,55,56,57,58,59,60,61,63,64,127,128,255,256)
         if finish_order else (0,1,10,15,16,63,64,127,128,255,256))
 profiles=[];reached=set();stop=0x3FFF if finish_order else 0xCA37
 marker_fields=['ActiveCode','CompletionCode',*[f'Unknown{i:02}' for i in range(2,11)]]
 if finish_order:
  from VerifySources import structure_symbols
  symbols=structure_symbols()
  assert symbols['FMAPMARKERCODES']==11
  assert all(symbols['FMAPMARKERCODES.'+name.upper()]==index for index,name in enumerate(marker_fields))
  marker_source=ROOT/'Source/Station/Data/MapAuxiliaryCodes.asm'
  marker_code=[line.split(';',1)[0].strip() for line in marker_source.read_text(encoding='utf-8-sig').splitlines()]
  assert 'assert $ == #99A3' in marker_code and any('FMapMarkerCodes {' in line for line in marker_code)
 for count in counts:
  for layout in (0,0x20,0xC0,0xFF):
   memory=Memory(65536)
   memory[0x6000:0x10000]=station;memory[0xC000:0xC000+len(karta)]=karta
   assert memory[0x9906]==0x64
   # Подготовка только первых байтов записей, оригинальные инструкции и стек не пересекаются с фикстурой.
   for index in range(count):memory[0x993D+5*index]=0
   memory[0x993D+5*count]=0x80
   memory[0x9970]=layout;memory[0x6309:0x630B]=(0x993D).to_bytes(2,'little')
   memory[0x7FFE:0x8000]=bytes((0xFF,0x3F))
   expected=bytearray(memory);wanted=(layout&0xF0)|(count&255);expected[0x9970]=wanted
   byte_count=count&255
   order=bytes((5*index)&255 for index in range(byte_count)) if finish_order else b''
   if order:expected[0x9971:0x9971+len(order)]=order
   seed=(len(profiles)*73)&255
   cpu=Simulator(memory,dict(PC=0xC9FB,SP=0x7FFE,R=seed,IX=0x2468,IY=0x5C3A))
   memory.writes=[];memory.recording=True;m1=0
   # Исполнение исходного префикса либо всей процедуры до RET с наблюдением каждого байта записи.
   for steps in range(4000):
    pc=cpu.registers[PC]
    if pc==stop:break
    row=code[pc];raw=bytes.fromhex(row['hex']);reached.add(pc)
    assert bytes(memory[pc:pc+len(raw)])==raw
    m1+=2 if raw[0] in (0xCB,0xED,0xDD,0xFD) else 1
    cpu.run()
   else:raise AssertionError(('подсчёт не завершился',count,layout))
   memory.recording=False;r=cpu.registers
   if finish_order:
    out_hl=0x9971+byte_count if byte_count else 0x993D+5*(count+1)
    out_a=(5*byte_count)&255
    out_f=add_flags((5*(byte_count-1))&255,5) if byte_count else 0x54
    assert (r[A],r[F],r[B],r[C],r[SP])==(out_a,out_f,0,0xFB,0x8000)
    assert r[H]*256+r[L]==out_hl
   else:
    assert (r[A],r[F],r[B],r[C],r[SP])==(wanted,or_flags(wanted),byte_count,0xFB,0x7FFE)
    assert r[H]*256+r[L]==0x993D+5*(count+1)
   assert r[15]==(seed&128)|((seed+m1)&127)
   assert memory==expected
   assert memory.writes==[(0x6309,0x3D),(0x630A,0x99),(0x9970,wanted)]+list(enumerate(order,0x9971))
   marker_writes=[dict(field=name,address=0x99A3+index,
                       value=order[0x99A3+index-0x9971])
                  for index,name in enumerate(marker_fields) if len(order)>0x99A3+index-0x9971]
   profile=dict(prepared_records=count,initial_Layout=layout,byte_count=byte_count,
    final_Layout=wanted,terminator_address=0x993D+5*count,final_HL=r[H]*256+r[L],
    order_bytes_written=len(order),marker_code_writes=marker_writes,CPU_steps=steps,M1=m1)
   if finish_order and byte_count>=51:
    assert memory[0x99A3]==0xFA
    caller_context=list(r)
    # Проверка наблюдения чтений исходной LD A,(HL), после контроля регистры восстановлены.
    assert auxiliary_code[0xC100]['operation']=='LD A,(HL)'
    for address in (0x997B,0xCEC3):
     r[PC]=0xC100;r[H],r[L]=divmod(address,256);memory.auxiliary_reads=[]
     memory.auxiliary_recording=True;cpu.run();memory.auxiliary_recording=False
     assert r[A]==memory[address] and memory.auxiliary_reads.count(address)==1
    r[:]=caller_context
    before_auxiliary=bytes(memory);memory.writes=[];memory.auxiliary_reads=[]
    # Подготовленная передача PC в блок обхода, данные и остальные регистры не переносятся в другую память.
    r[PC]=0xC0F9;memory.recording=True;auxiliary_m1=0;auxiliary_positions=[]
    for auxiliary_steps in range(16):
     pc=r[PC]
     if pc==0xC124:break
     row=auxiliary_code[pc];raw=bytes.fromhex(row['hex'])
     assert bytes(memory[pc:pc+len(raw)])==raw
     auxiliary_positions.append(pc)
     auxiliary_m1+=2 if raw[0] in (0xCB,0xED,0xDD,0xFD) else 1
     memory.auxiliary_recording=True;cpu.run();memory.auxiliary_recording=False
    else:raise AssertionError(('нет раннего выхода дополнительных маркеров',count,layout))
    memory.recording=False
    assert (r[A],r[F],r[H]*256+r[L],r[8]*256+r[9])==(0xFA,or_flags(0xFA)|0x10,0x99A4,0x997B)
    assert all(r[index]==caller_context[index] for index in (*range(2,6),*range(10,15),*range(16,24),26,27))
    assert auxiliary_m1==8 and r[15]==(caller_context[15]&128)|((caller_context[15]+8)&127)
    assert not memory.writes and bytes(memory)==before_auxiliary
    assert memory.auxiliary_reads.count(0x99A3)==1
    assert not any(0x997B<=address<0x99A3 or 0xCDC3<=address<0xD0C3 for address in memory.auxiliary_reads)
    profile['auxiliary_handoff']=dict(prepared_PC=0xC0F9,stop_PC=0xC124,
     instruction_positions=auxiliary_positions,M1=auxiliary_m1,first_code=0xFA,
     key_reads=0,marker_resource_reads=0,first_code_reads=1,RAM_writes=0,
     positive_read_controls=[0x997B,0xCEC3],all_RAM_unchanged=True,
     caller_control_flow_to_block_not_executed=True)
   profiles.append(profile)
 if finish_order:
  sample=next(row for row in profiles if row['prepared_records']==61 and row['initial_Layout']==0)
  assert bytes(row['value'] for row in sample['marker_code_writes'])==bytes.fromhex('faff04090e13181d22272c')
 result=dict(passed=True,method=('original_secondary_point_order_full_return_on_prepared_overcapacity_lists'
  if finish_order else 'original_count_loop_on_prepared_overcapacity_RAM_lists_until_Layout_store'),
  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
  original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
  layout_origins_report_sha256=sha256(dependency).hexdigest(),cases=len(profiles),profiles=profiles,
  original_instruction_positions_reached=sorted(reached),prepared_counts=list(counts),
  original_capacity=10,stop_PC=stop,exact_three_RAM_writes_and_full_64K_compared=not finish_order,
  exact_RAM_write_sequence_and_full_64K_compared=True,
  every_executed_instruction_original_bytes_checked=True,byte_counter_wrap_at_256_checked=True,
  first_byte_fixture_step=5,maximum_prepared_terminator_address=0x993D+5*256,
  output_order_array_construction_executed=finish_order,prepared_overcapacity_inputs_native_origin_proved=False,
  global_Layout_high_bit_purpose_proved=False,IRQ_executed=False,assembly_executed=False,native_execution=False)
 if finish_order:
  result.update(count_prefix_report_sha256=sha256((reports/'SecondaryPointOrderOvercapacityCountVerification.json').read_bytes()).hexdigest(),
   maximum_order_write_address=0x9971+max(count&255 for count in counts)-1,
   marker_code_field_aliases=[dict(field=name,address=0x99A3+index,
    minimum_byte_count=0x99A3+index-0x9971+1,value=(5*(0x99A3+index-0x9971))&255)
    for index,name in enumerate(marker_fields)],
   structure_source_sha256=sha256((ROOT/'Includes/Structs/Include.inc').read_bytes()).hexdigest(),
   marker_codes_source_path=marker_source.relative_to(ROOT).as_posix(),
   marker_codes_source_sha256=sha256(marker_source.read_bytes()).hexdigest(),
   auxiliary_handoff_cases=sum('auxiliary_handoff' in row for row in profiles),
   post_RET_PC_handoff_prepared=True,full_DrawMapScene_and_second_list_executed=False)
  assert result['auxiliary_handoff_cases']==64
 name='SecondaryPointOrderOvercapacityWriteVerification.json' if finish_order else 'SecondaryPointOrderOvercapacityCountVerification.json'
 (reports/name).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,cases=len(profiles),maximum_records=max(counts),byte_wrap_checked=True,full_return=finish_order)))
 return result


def check_original_state_order(*, all_cursors=False):
 """Полный пересчёт на восьми исходных блоках состояния, включая нулевой SAVE5.

 Документация: ../../../Docs/SecondaryPointOrder.md#пересчёт-на-исходных-блоках-состояния
 """
 from hashlib import sha256
 if not all_cursors:check_overcapacity_count_prefix(finish_order=True)
 reports=ROOT/'Tools/Disasm/Reports'
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 payload=lambda slot:disk[entries[slot]['offset']:entries[slot]['offset']+entries[slot]['length']]
 station,karta=payload(4),payload(7)
 flow_bytes=(reports/'ControlFlow.json').read_bytes();flow=json.loads(flow_bytes)
 code={row['address']:row for group in flow if group['name']=='Map'
       for row in group['instructions'] if 0xC9FB<=row['address']<0xCA45}
 for row in code.values():
  raw=bytes.fromhex(row['hex']);offset=entries[7]['offset']+row['offset']
  assert row['slot']==7 and disk[offset:offset+len(raw)]==raw
 count_pc=next(pc for pc,row in code.items() if 0xCA18<=pc<0xCA2E and row['operation']=='LD A,(HL)')
 class Memory(bytearray):
  recording=False
  def __getitem__(self,address):
   value=super().__getitem__(address)
   if self.recording and isinstance(address,int) and self.registers[PC]==count_pc:
    if address==self.registers[H]*256+self.registers[L]:self.count_reads.append((address,value))
   if self.recording and isinstance(address,int):
    if self.registers[PC]==0xCA01 and address==self.registers[H]*256+self.registers[L]:self.backward_reads.append((address,value))
    if address in (0x9904,0x9905,0x9907,0x9909):self.unknown_context_reads.append((self.registers[PC],address,value))
   return value
  def __setitem__(self,address,value):
   if self.recording:
    assert isinstance(address,int)
    self.writes.append((address,value))
   super().__setitem__(address,value)
 # Проверка наблюдателя четырьмя настоящими чтениями, чтобы отсутствие обращений в основных профилях было проверяемым.
 probe=Memory(65536);probe[0x4000:0x400C]=bytes.fromhex('3a04993a05993a07993a0999')
 probe_cpu=Simulator(probe,dict(PC=0x4000));probe.registers=probe_cpu.registers
 probe.count_reads=[];probe.backward_reads=[];probe.unknown_context_reads=[];probe.writes=[];probe.recording=True
 for _ in range(4):probe_cpu.run()
 positive_reads=[(0x4000+3*index,address,0) for index,address in enumerate((0x9904,0x9905,0x9907,0x9909))]
 assert probe.unknown_context_reads==positive_reads and not probe.writes
 profiles=[];cases=0
 for slot in (4,11,12,13,14,15,16,17):
  state_offset=0x383B if slot==4 else 0x3BBD if slot==17 else 0
  state=payload(slot)[state_offset:state_offset+512]
  assert len(state)==512
  if slot==15:assert state==bytes(512)
  runs=[]
  for initial_cursor,seed in ((0x993D+5*index,seed) for index in range(10 if all_cursors else 1) for seed in (0,127,128,255)):
   memory=Memory(65536)
   memory[0x6000:0x10000]=station;memory[0xC000:0xC000+len(karta)]=karta
   memory[0x983B:0x9A3B]=state
   memory[0x6309:0x630B]=initial_cursor.to_bytes(2,'little');memory[0x7FFE:0x8000]=bytes((255,63))
   before=bytes(memory)
   # Независимый поиск конца и количества по исходным данным, включая байты после блока состояния.
   address=0x993D;count=0;reads=[]
   for _ in range(65536):
    value=before[address];reads.append((address,value));address=(address+5)&65535
    if 0x7F<=value<0xFF:break
    if value!=0xFF:count=(count+1)&255
   else:raise AssertionError(('нет маркера подсчёта',slot))
   cursor=initial_cursor;backward_reads=[]
   for _ in range(65536):
    backward_reads.append((cursor,before[cursor]))
    if before[cursor]<0x7F:break
    cursor=(cursor-5)&65535
   else:raise AssertionError(('нет конца обратного поиска',slot))
   cursor=max(cursor,0x993D)
   assert count==(58 if slot==15 else 0)
   layout=(before[0x9970]&0xF0)|count
   expected=bytearray(before);expected[0x6309:0x630B]=cursor.to_bytes(2,'little');expected[0x9970]=layout
   order=bytes((5*index)&255 for index in range(count))
   expected[0x9971:0x9971+len(order)]=order
   cpu=Simulator(memory,dict(PC=0xC9FB,SP=0x7FFE,R=seed,HL=0x1357,DE=0x2468,BC=0x369C,
                           AF=0x5A5D,IX=0x2468,IY=0x5C3A))
   r=cpu.registers;r[14]=seed^0xA5;r[26]=seed&1;r[27]=seed%3;initial=list(r)
   memory.registers=r;memory.count_reads=[];memory.backward_reads=[];memory.unknown_context_reads=[];memory.writes=[];memory.recording=True;m1=0
   # Полное исполнение оригинальной процедуры до RET, исходные данные SAVE не дополняются слотами или маркерами.
   for steps in range(5000):
    pc=r[PC]
    if pc==0x3FFF:break
    row=code[pc];raw=bytes.fromhex(row['hex'])
    assert bytes(memory[pc:pc+len(raw)])==raw
    m1+=2 if raw[0] in (0xCB,0xED,0xDD,0xFD) else 1
    cpu.run()
   else:raise AssertionError(('нет возврата на исходном состоянии',slot,seed))
   memory.recording=False
   out_hl=0x9971+count if count else address
   out_a=(5*count)&255;out_f=add_flags((5*(count-1))&255,5) if count else 0x54
   wanted=list(initial);wanted[:8]=[out_a,out_f,0,0xFB,0,5,out_hl>>8,out_hl&255]
   wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+m1)&127)
   assert all(r[index]==wanted[index] for index in range(len(r)) if index!=25)
   assert memory==expected and memory.count_reads==reads
   assert memory.backward_reads==backward_reads and not memory.unknown_context_reads
   assert memory.writes==[(0x6309,cursor&255),(0x630A,cursor>>8),(0x9970,layout)]+list(enumerate(order,0x9971))
   assert cursor==(initial_cursor if slot==15 else 0x993D)
   runs.append(dict(initial_R=seed,initial_Cursor=initial_cursor,final_Cursor=cursor,
    backward_reads=backward_reads,unknown_context_reads=memory.unknown_context_reads,
    CPU_steps=steps,M1=m1,final_AF=out_a*256+out_f,final_HL=out_hl))
   cases+=1
  terminator=reads[-1][0]
  owners=[dict(PC=row['address'],operation=row['operation'],slot=row['slot'],file_offset=row['offset'])
          for group in flow if group['name']=='Station' for row in group['instructions']
          if row['address']<=terminator<row['address']+len(bytes.fromhex(row['hex']))]
  if slot==15:
   assert terminator==0x9A5F and reads[-1][1]==0x9A
   assert [(row['PC'],row['operation']) for row in owners]==[(0x9A5D,'LD (#9A99),A')]
   assert before[0x9A5D:0x9A60]==bytes.fromhex('32999a')
  profiles.append(dict(slot=slot,state_file_offset=state_offset,state_sha256=sha256(state).hexdigest(),
   original_end_byte=before[0x996F],count=count,final_Layout=layout,output_order_bytes=len(order),
   last_order_write=0x9971+len(order)-1 if order else None,count_reads=reads,
   terminator_address=terminator,terminator_value=reads[-1][1],terminator_instruction_owners=owners,runs=runs))
 result=dict(passed=True,method='original_STATIONF_SAVE_and_ACTION_state_blocks_in_full_secondary_order_model',
  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),original_disk_sha256=manifest['sha256'],
  control_flow_sha256=sha256(flow_bytes).hexdigest(),cases=cases,profiles=profiles,
  state_block_destination=0x983B,state_block_bytes=512,prepared_initial_Cursor=None if all_cursors else 0x993D,
  prepared_initial_Cursors=list(range(0x993D,0x996B,5)) if all_cursors else [0x993D],
  unknown_context_bytes_observed=[0x9904,0x9905,0x9907,0x9909],unknown_context_reads_absent=True,
  unknown_context_observer_positive_control_reads=positive_reads,
  backward_read_sequence_compared=True,
  Station_memory_outside_state_from_original_disk=True,original_runtime_startup_not_executed=True,
  exact_full_64K_and_write_sequence_compared=True,all_registers_except_T_compared=True,
  every_executed_Map_instruction_original_bytes_checked=True,count_read_sequence_compared=True,
  UI_SAVE5_selection_and_TR_DOS_load_not_executed=True,full_graphics_refresh_not_executed=True,
  IRQ_executed=False,assembly_executed=False,native_execution=False)
 assert cases==(320 if all_cursors else 32)
 report_name='OriginalStateSecondaryCursorDomainVerification.json' if all_cursors else 'OriginalStateSecondaryOrderVerification.json'
 (reports/report_name).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,cases=cases,original_states=len(profiles),SAVE5_count=58,SAVE5_Layout=0x3A)))
 return result


def check_order_slot_backward_reads():
 """Условные чтения девяти полей станционных ORDER-совместимых записей.

 Документация: ../../../Docs/StationOrderCompatibleSlots.md#обратный-поиск-курсора-в-полях-трёх-записей
 """
 from hashlib import sha256
 import re
 reports=ROOT/'Tools/Disasm/Reports'
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
 assert sha256(disk).hexdigest()==manifest['sha256']
 entries={row['slot']:row for row in manifest['entries']}
 def payload(slot):
  entry=entries[slot];return disk[entry['offset']:entry['offset']+entry['length']]
 station,karta=payload(4),payload(7)
 baseline=bytearray(65536);baseline[0x6000:0x6000+len(station)]=station
 baseline[0xC000:0xC000+len(karta)]=karta
 assert len(baseline)==65536
 flow_bytes=(reports/'ControlFlow.json').read_bytes()
 region=next(row for row in json.loads(flow_bytes) if row['name']=='Map')
 code={row['address']:row for row in region['instructions'] if 0xC9FB<=row['address']<0xCA1B}
 assert len(code)==16
 for row in code.values():
  raw=bytes.fromhex(row['hex']);position=entries[row['slot']]['offset']+row['offset']
  assert row['slot']==7 and disk[position:position+len(raw)]==raw
 structures=(ROOT/'Includes/Structs/Include.inc').read_text(encoding='utf-8')
 body=structures.split('struct FActionOrderRecord',1)[1].split('                ends',1)[0]
 fields=re.findall(r'^(\w+)\s+db\s+#00',body,re.M)
 assert fields==['Marker']+[f'Byte{i:02d}' for i in range(1,16)]
 class Memory(bytearray):
  recording=False
  def __getitem__(self,address):
   value=super().__getitem__(address)
   if self.recording and isinstance(address,int) and self.registers[PC]==0xCA01:
    if address==self.registers[H]*256+self.registers[L]:self.reads.append((address,value))
   return value
  def __setitem__(self,address,value):
   if self.recording:
    assert isinstance(address,int);self.writes.append((address,value))
   super().__setitem__(address,value)
 profiles=[];cases=0
 # Поиск последовательности девяти полей с шагом пять, предшествующие остановки явно снимаются стендом.
 targets=list(range(0x98F2,0x98C5,-5))
 assert len(targets)==9 and baseline[0x98C5]==1
 for target in targets:
  record,offset=divmod(target-0x98C6,16)
  assert 0<=record<3 and fields[offset]==f'Byte{offset:02d}' and baseline[target]==0
  assert baseline[target-5]==(1 if target==targets[-1] else 0)
  original=baseline.copy();original[0x6309:0x630B]=b'\x3D\x99'
  forced=list(range(0x993D,target,-5))
  for address in forced:original[address]=255
  outcomes={};maximum_steps=0
  # Проверка всех байтов поля, 00..7E останавливают поиск, 7F..FF требуют следующего чтения.
  for value in range(256):
   memory=Memory(original);memory[target]=value
   cpu=Simulator(memory,{'PC':0xC9FB,'SP':0x7000,'BC':0x1256,'DE':0x2468,'HL':0x3579})
   memory.registers=cpu.registers;memory.reads=[];memory.writes=[];memory.recording=True
   expected_reads=[(address,255) for address in forced]+[(target,value)]
   if value>=0x7F:expected_reads.append((target-5,baseline[target-5]))
   before=bytes(memory)
   for steps in range(500):
    pc=cpu.registers[PC]
    if pc==0xCA1B:break
    row=code[pc];raw=bytes.fromhex(row['hex'])
    assert memory[pc:pc+len(raw)]==raw
    cpu.run()
   else:raise AssertionError('Обратный поиск не дошёл до прямого подсчёта')
   assert memory.reads==expected_reads,(target,value,memory.reads,expected_reads)
   assert memory.writes==[(0x6309,0x3D),(0x630A,0x99)]
   assert bytes(memory)==before and cpu.registers[H]*256+cpu.registers[L]==0x993D
   assert cpu.registers[SP]==0x7000
   group='stop_at_field' if value<0x7F else 'continue_to_next_original_byte'
   outcomes[group]=outcomes.get(group,0)+1;maximum_steps=max(maximum_steps,steps);cases+=1
  assert outcomes==dict(stop_at_field=127,continue_to_next_original_byte=129)
  profiles.append(dict(address=target,record=f'Slot{record}',field=fields[offset],field_offset=offset,
   original_value=baseline[target],forced_FF_addresses=forced,next_original_address=target-5,
   next_original_value=baseline[target-5],outcomes=outcomes,maximum_instructions=maximum_steps))
 result=dict(passed=True,method='original_backward_cursor_prefix_with_forced_prior_skips_and_all_order_field_bytes',
  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),original_disk_sha256=manifest['sha256'],
  control_flow_sha256=sha256(flow_bytes).hexdigest(),cases=cases,profiles=profiles,
  original_instructions_checked=len(code),entry=0xC9FB,stop_before=0xCA1B,read_pc=0xCA01,
  every_executed_instruction_original_bytes_checked=True,exact_data_read_and_write_sequences_checked=True,
  full_64K_unchanged_after_prefix=True,final_cursor=0x993D,SP_preserved=True,
  earlier_backward_stops_deliberately_forced_to_FF=True,original_startup_or_game_reachability_proved=False,
  original_ORDER_delivery_semantics_proved=False,forward_count_or_graphics_executed=False,
  IRQ_executed=False,assembly_executed=False,native_execution=False)
 (reports/'SecondaryOrderBackwardSlotAliasesVerification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(dict(passed=True,cases=cases,conditional_slot_fields=len(profiles))))
 return result


if __name__=='__main__':
 if '--order-backward-aliases' in sys.argv:check_order_slot_backward_reads()
 elif '--original-cursor-domain' in sys.argv:check_original_state_order(all_cursors=True)
 else:main()
