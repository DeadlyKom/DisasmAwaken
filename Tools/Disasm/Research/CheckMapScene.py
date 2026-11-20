"""Весь C000, исходные дуга, шесть маркеров, внутренняя цепочка и 512 секторных слов."""
# Документация [хвосты фаз в полном проходе](../../../Docs/MapMarkerSprites.md#наблюдение-в-полной-композиции-карты)
from pathlib import Path
from collections import Counter, defaultdict
import hashlib,json,random,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP,PC
from CheckRowHighlight import make_context
from CheckArcDispatcher import reference as arc_reference
from CheckVisibleMapPoints import visible_points
from CheckMapLine import points as line_points
from CheckInsetFrame import bitmap_address
from CheckInitialZeroTailAccesses import WatchedCPU
from ClassifyMapArchivedAlignment import FORMAT as MAP_ALIGNMENT_FORMAT


def key(x,y):return bytes([x>>8,y>>8,x&255,y&255])


def marker(screen,source,address,x,y,ox,oy,width,height):
 dx=(x-ox-3)&65535;dy=(y-oy-3)&65535
 if dx>=((width-8)&255) or dy>=((height-7)&255):return False
 phase=(dx&7)*16;resource=source[address-0xC000:address-0xC000+128]
 for row in range(7):
  target=bitmap_address(16+dy+row,1+dx//8)-0x4000
  screen[target]^=resource[phase+2*row];screen[target+1]^=resource[phase+2*row+1]
 return True


class RangeMemory(bytearray):
 active = False

 def __init__(self):
  super().__init__(65536)
  self.source_map=(ROOT/'Tools/Disasm/Reports/SourceMap.json').read_bytes()
  self.ranges=[row for row in json.loads(self.source_map)
               if row['slot']==7 and row.get('format')==MAP_ALIGNMENT_FORMAT]
  self.watched={0xC000+offset:row['path'] for row in self.ranges
                for offset in range(row['offset'],row['offset']+row['length'])}
  assert len(self.ranges)==3 and len(self.watched)==154
  self.accesses=defaultdict(Counter)

 def observe(self,mode,address):
  if self.active and isinstance(address,int) and address in self.watched:
   self.accesses[self.watched[address]][mode,self.registers[PC],address]+=1

 def __getitem__(self,address):
  self.observe('read',address)
  return super().__getitem__(address)

 def __setitem__(self,address,value):
  self.observe('write',address)
  super().__setitem__(address,value)

 def save(self,scenes):
  result=dict(passed=True,source_map_sha256=hashlib.sha256(self.source_map).hexdigest(),
   checked_ranges=len(self.ranges),checked_bytes=len(self.watched),scene_cases=scenes,
   accesses=[dict(path=path,entries=[dict(mode=mode,pc=pc,address=address,count=count)
                    for (mode,pc,address),count in sorted(entries.items())]) for path,entries in sorted(self.accesses.items())],
   original_map_code_executed=True,irq_executed=False,full_game_paths_proved=False,assembly_executed=False)
  (ROOT/'Tools/Disasm/Reports/MapUnclassifiedAccesses.json').write_text(json.dumps(result,indent=2)+'\n','utf-8')
  print(json.dumps(result,indent=2))


class MarkerResourceMemory(bytearray):
 active=False
 recording=False

 def __init__(self):
  super().__init__(65536)
  from MarkerSpriteTables import RESOURCES
  self.resources=RESOURCES
  self.accesses=Counter()

 def observe(self,mode,address):
  if not self.active or not self.recording:return
  if isinstance(address,int):
   addresses=(address,) if 0xCDC3<=address<0xD0C3 else ()
  else:
   start,stop,step=address.indices(len(self))
   addresses=range(max(start,0xCDC3),min(stop,0xD0C3)) if step==1 else (a for a in range(start,stop,step) if 0xCDC3<=a<0xD0C3)
  for item in addresses:self.accesses[mode,self.registers[PC],item]+=1

 def __getitem__(self,address):
  self.observe('read',address)
  return super().__getitem__(address)

 def __setitem__(self,address,value):
  self.observe('write',address)
  super().__setitem__(address,value)

 def positive_control(self,sim,source):
  flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
  rows=[row for region in flow if region['name']=='Map' for row in region['instructions'] if 0xC231<=row['address']<0xC325]
  read=next(row for row in rows if row['operation']=='XOR (HL)')
  write=next(row for row in rows if row['operation']=='LD (DE),A')
  for row in (read,write):
   assert bytes(source[row['offset']:row['offset']+len(bytes.fromhex(row['hex']))])==bytes.fromhex(row['hex'])
  self.recording=True
  for name,base in self.resources:
   for phase in range(8):
    for field in (14,15):
     address=base+16*phase+field
     assert not self.active and self[address]==0
     sim.registers[H],sim.registers[L]=address>>8,address&255
     sim.registers[A]=0;sim.registers[PC]=read['address'];sim.run()
     sim.registers[D],sim.registers[E]=address>>8,address&255
     sim.registers[A]=0;sim.registers[PC]=write['address'];sim.run()
  expected={(mode,pc,base+16*phase+field):1 for mode,pc in (('read',read['address']),('write',write['address']))
            for name,base in self.resources for phase in range(8) for field in (14,15)}
  assert dict(self.accesses)==expected
  self.recording=False;self.accesses.clear()
  return dict(reads=96,writes=96,original_read_instruction=read['address'],original_write_instruction=write['address'])

 def save_markers(self,cases,markers,previous,positive,source):
  assert not self.active
  records=[];body_reads=0
  for name,base in self.resources:
   entries=[(mode,pc,address,count) for (mode,pc,address),count in self.accesses.items() if base<=address<base+128]
   assert all(mode=='read' and (address-base)%16<14 for mode,pc,address,count in entries)
   phases=sorted({(address-base)//16 for mode,pc,address,count in entries})
   offsets=sorted({(address-base)%16 for mode,pc,address,count in entries})
   assert phases==list(range(8)) and offsets==list(range(14))
   reads=sum(count for mode,pc,address,count in entries);body_reads+=reads
   records.append(dict(name=name,base=base,reads=reads,phases=phases,field_offsets=offsets,
                       read_instruction_PCs=sorted({pc for mode,pc,address,count in entries})))
  assert body_reads==14*markers
  report=dict(passed=True,scene_cases=cases,visible_marker_calls=markers,marker_body_reads=body_reads,
   resources=records,tail_addresses_observed=96,tail_reads=0,tail_writes=0,all_resource_writes=0,
   positive_control=positive,original_map_sha256=hashlib.sha256(bytes(source)).hexdigest(),
   previous_scene_report_sha256=hashlib.sha256(previous).hexdigest(),previous_scene_report_preserved=True,
   original_scene_call_chain_executed=True,observer_active_only_during_CPU_run=True,
   observer_handles_scalar_and_slice_accesses=True,halt_wakeup_fixture=True,irq_executed=False,
   all_geometries_lists_and_other_readers_exhausted=False,global_tail_purpose_proved=False,
   full_game_loop_proved=False,assembly_executed=False,native_execution=False)
  (ROOT/'Tools/Disasm/Reports/MapSceneMarkerTailAccessVerification.json').write_text(json.dumps(report,indent=2)+'\n','utf-8')
  print(json.dumps({k:v for k,v in report.items() if k!='resources'},indent=2))


def main(trace_unknown=False,trace_marker_tails=False):
 assert not (trace_unknown and trace_marker_tails)
 previous=(ROOT/'Tools/Disasm/Reports/MapSceneVerification.json').read_bytes() if trace_marker_tails else None
 _,source,banks=make_context();memory=MarkerResourceMemory() if trace_marker_tails else RangeMemory() if trace_unknown else bytearray(65536)
 memory[0x4000:0x8000]=bytes(banks[5]);memory[0x8000:0xC000]=bytes(banks[2]);memory[0xC000:0xC000+len(source)]=source
 sim=WatchedCPU(memory) if trace_unknown or trace_marker_tails else Simulator(memory)
 if trace_unknown or trace_marker_tails:memory.registers=sim.registers
 if trace_marker_tails:
  positive=memory.positive_control(sim,source)
  memory.recording=True
 initial=get_registers({'SP':0x7FFE,'HL':0x1357,'DE':0x247A,'BC':0x36C9,'AF':0x5A5D,'IX':0x2468,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 memory[0x7FFE:0x8000]=bytes([255,63]);sim.registers[:]=initial;sim.registers[D]=sim.registers[E]=0;sim.run(start=0xC49B,stop=0x3FFF)
 rng=random.Random(0xC000);cases=arcs=markers=stars=chains=shared_snapshot_cases=0
 original_shared_codes=bytes(banks[2][0x19A3:0x19AE])+bytes([0x81])
 for width,height in ((128,96),(208,112)):
  sim.registers[:]=initial;r=sim.registers;r[H],r[L]=height-1,width-1;r[D]=r[E]=0;sim.run(start=0xD0C3,stop=0x3FFF)
  for seed in range(512):
   ox,oy=((0x1234,0x5678),(0x12C8,0x56C8),(0x12FF,0x56FF),(0x1200,0x5600))[seed&3]
   w=(0,1,2,6,0x0100,0x0300,0x2800,0x5500,0xAA55,0xFFFF)[seed%10];rbyte=(3*((w>>8) if w>>8 else (w&255)//2))&255
   mode_parameter=(seed*37)&255;mode=0x38 if mode_parameter&1 else 0x30
   def coordinate():return (ox+rng.randrange(-96,width+96))&65535,(oy+rng.randrange(-96,height+96))&65535
   primary=(ox+(seed*17)%(width+192)-96,oy+(seed*23)%(height+192)-96);primary=tuple(v&65535 for v in primary)
   selected=coordinate();cursor=coordinate();cursor_missing=bool(seed&4)
   count_a=seed%11;count_b=(seed//3)%6;count_aux=(seed//7)%11
   records_a=[];table_a=bytearray([255]*51)
   for index in range(count_a):
    if (seed+index)%4==0:continue
    point=coordinate();records_a.append(point);table_a[5*index:5*index+5]=key(*point)+bytes([index])
   table_a[5*count_a]=0x80 if seed&1 else 0xFE
   local_b=[(rng.randrange(width),rng.randrange(height)) for _ in range(count_b)]
   records_b=[((ox+x)&65535,(oy+y)&65535) for x,y in local_b]
   table_b=bytearray([255]*51)
   for index,point in enumerate(records_b):table_b[5*index:5*index+5]=key(*point)+bytes([index])
   table_b[5*count_b]=255 if seed&8 else 128
   auxiliary=[coordinate() for _ in range(10)];codes=bytes(0 if (seed+i)%3==0 else 1+(seed+i)%127 for i in range(count_aux))+bytes([0x80+(seed&127)])
   if seed%16==0:codes=original_shared_codes;count_aux=11;shared_snapshot_cases+=1
   chain_count=min(count_b,(seed//5)%6);style=seed&3;order=list(range(chain_count));rng.shuffle(order)
   if chain_count and seed&16:order=[0]*chain_count
   order_data=bytes([((seed>>4)&3)*64+style*16+chain_count])+bytes(5*i for i in order)+bytes(10-chain_count)
   tables=bytearray(rng.randrange(256) for _ in range(1024))
   if seed&32 and (ox&255)+width>256 and (oy&255)+height>256:tables[-2:]=bytes(2)
   else:tables[-2:]=bytes([ox&255,oy&255])
   baseline=bytes((i*53+(i>>8)*11+seed)&255 for i in range(0x1B00));expected=bytearray(baseline)
   sx=(primary[0]-ox-width//2)&65535;sy=(oy-primary[1]+height//2)&65535
   ax=sx if sx<32768 else 65536-sx;ay=sy if sy<32768 else 65536-sy;pass_x=ax<rbyte+width//2;draw_arc=pass_x and ay<rbyte+height//2
   quadrant=int(sx<32768)|(int(sy<32768)<<1)
   if draw_arc:expected,_,_=arc_reference(expected,rbyte,ax&255,ay&255,quadrant,mode,width,height);arcs+=1
   # Воспроизведение фактического порядка ресурсов маркеров до изменения линии и секторных пикселей.
   for address,point in [(0xCFC3,primary),(0xCDC3,selected),*([(0xCF43,cursor)] if not cursor_missing else []),
                         *((0xD043,p) for p in records_a),*((0xCEC3,auxiliary[i]) for i in range(count_aux) if codes[i]),
                         *((0xCE43,p) for p in records_b)]:markers+=marker(expected,source,address,*point,ox,oy,width,height)
   if count_b and chain_count>=2:
    for first,second in zip(order,order[1:]):
     for x,y in line_points(local_b[first],local_b[second]):
      address=bitmap_address(16+y,(8+x)//8)-0x4000;mask=128>>(x&7)
      if style==0:expected[address]&=255^mask
      elif style==1:expected[address]|=mask
      else:expected[address]^=mask
    chains+=1
   accepted=list(visible_points(tables,ox&255,oy&255,width,height))
   for _,x,y in accepted:expected[bitmap_address(16+y,(8+x)//8)-0x4000]^=128>>(x&7)
   stars+=len(accepted)
   # Подготовка согласованного снимка входных списков и координат, исходные ресурсы остаются в банке.
   memory[0x4000:0x5B00]=baseline;memory[0x6300:0x6306]=bytes([ox&255,oy&255,ox>>8,oy>>8,width,height]);memory[0x6309:0x630B]=(0xB400).to_bytes(2,'little')
   memory[0x983F:0x9843]=key(*primary);memory[0x9844:0x9848]=key(*selected);memory[0x988E:0x9890]=w.to_bytes(2,'little')
   memory[0x990A:0x993D]=table_a;memory[0x993D:0x9970]=table_b;memory[0x9970:0x997B]=order_data
   memory[0x997B:0x99A3]=b''.join(key(*point) for point in auxiliary);memory[0x99A3:0x99A3+len(codes)]=codes
   memory[0xB400:0xB405]=bytes([255])*5 if cursor_missing else key(*cursor)+bytes([0])
   memory[0xF200:0xF600]=tables;memory[0xDFAB:0xDFAF]=bytes([0xA7])*4
   for address in (0xE426,0xE438,0xE44F,0xE460):memory[address]=0x38
   sim.registers[:]=initial;r=sim.registers;r[A]=mode_parameter
   sim.run(start=0xC000,stop=0xC14B);before_tail=list(r);assert memory[0xC14B]==0x76
   # Явное пробуждение HALT, без исполнения ISR или аппаратной синхронизации.
   r[PC]=0xC14C;sim.run(stop=0x3FFF)
   assert memory[0x4000:0x5B00]==expected,(width,height,seed,draw_arc,[(hex(i+0x4000),a,b) for i,(a,b) in enumerate(zip(memory[0x4000:0x5B00],expected)) if a!=b][:12])
   assert memory[0xF200:0xF600]==tables and memory[0x990A:0x993D]==table_a and memory[0x993D:0x9970]==table_b and memory[0x9970:0x997B]==order_data
   assert memory[0xDFAB:0xDFAF]==bytes([ay&255 if pass_x else 0xA7,ax&255,quadrant if draw_arc else 0xA7,rbyte])
   assert memory[0xDFC4]==mode_parameter and all(memory[a]==(mode if draw_arc else 0x38) for a in (0xE426,0xE438,0xE44F,0xE460))
   assert (r[H]*256+r[L],r[D]*256+r[E],r[B]*256+r[C],r[SP])==(tables[-1]*256+tables[-2],(oy&255)*256+(ox&255),(1-height)&255,0x8000)
   assert r[F]&1==int(not accepted or accepted[-1][0]!=511) and r[10:12]==initial[10:12] and r[8:10]==before_tail[8:10]
   assert r[19]==before_tail[C]
   if accepted:
    _,x,y=accepted[-1];assert (r[22]*256+r[23],r[20]*256+r[21],r[18])==(0xF100+x,bitmap_address(16+y,(8+x)//8),x)
   assert memory[0xC22E:0xC230]==bytes([254,127])
   cases+=1
 report=dict(passed=True,cases=cases,arc_dispatch_calls=arcs,visible_marker_calls=markers,sector_pixel_xors=stars,nontrivial_chains=chains,
  method='entire_original_C000_arc_all_six_original_marker_resources_inside_point_chains_and_sector_pixels_against_composed_independent_bitmap_model',
  viewport_profiles=[[128,96],[208,112]],wrapped_sector_origins=True,all_chain_styles=True,empty_and_holey_lists=True,
  original_shared_code_snapshot_cases=shared_snapshot_cases,negative_guard_from_adjacent_interface_data_checked=True,
  general_register_sets_return_exchanged=True,final_carry_describes_last_sector_word=True,
  halt_wakeup_fixture=True,irq_executed=False,native_execution=False,assembly_executed=False,calls_stubbed=False,
  individually_clipped_chain_edges_tested=False,full_game_loop_proved=False)
 if trace_marker_tails:
  assert report==json.loads(previous)
  assert (ROOT/'Tools/Disasm/Reports/MapSceneVerification.json').read_bytes()==previous
  memory.save_markers(cases,markers,previous,positive,source)
 else:
  (ROOT/'Tools/Disasm/Reports/MapSceneVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
  print(json.dumps(report,ensure_ascii=False,indent=2))
 if trace_unknown:memory.save(cases)


if __name__=='__main__':main('--trace-unknown' in sys.argv[1:],'--trace-marker-tails' in sys.argv[1:])
