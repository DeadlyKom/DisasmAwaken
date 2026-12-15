"""Проверка фактических ресурсов, строк и фаз, без ассемблера и без переупаковки образа."""
from pathlib import Path
import hashlib,json
import re
from zipfile import ZipFile
from MarkerSpriteTables import RESOURCES
from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckActionArchivedFileEnd import read_space_file
from CheckControlsArchivedHyperEffect import read_entry
from CheckMusic import PC, SP, Simulator, get_registers
from CheckMusicGateTicks import Memory
ROOT=Path(__file__).resolve().parents[3]


def verify_original_payload(disk,manifest,entry,source):
 # Проверка оригинального образа и фактических границ каталожной записи KARTA.
 assert len(disk)==manifest['size'] and hashlib.sha256(disk).hexdigest()==manifest['sha256']
 header=disk[16*entry['slot']:16*(entry['slot']+1)]
 assert entry['slot']==7 and header[:9]==b'KARTA   C'
 assert int.from_bytes(header[11:13],'little')==entry['length']
 assert header[13]*256==entry['allocated_length']
 assert (header[15]*16+header[14])*256==entry['offset']
 assert len(source)==entry['allocated_length']
 assert source==disk[entry['offset']:entry['offset']+entry['allocated_length']]
 return dict(slot=entry['slot'],disk_offset=entry['offset'],logical_length=entry['length'],
  allocated_length=entry['allocated_length'],directory_header_hex=header.hex(),
  extracted_sector_payload_sha256=hashlib.sha256(source).hexdigest(),
  whole_allocated_payload_matches_original=True)


def compare_current_diamond_consumers(disk,manifest,karta):
 from CheckMissionOfferArchivePresence import find_all, inspect_packed_copies
 from CheckRowHighlight import make_context

 slots = {row['slot']:row for row in manifest['entries']}
 controls_offset = slots[23]['offset']
 controls_size = slots[23]['allocated_length']
 controls = disk[controls_offset:controls_offset+controls_size]
 patterns = {name:karta[address-0xC000:address-0xC000+128] for name,address in RESOURCES}
 raw_hits = {name:list(find_all(disk,image)) for name,image in patterns.items()}
 assert len({image for image in patterns.values()})==6
 for name,address in RESOURCES:
  expected = [slots[7]['offset']+address-0xC000]
  if name=='ActiveAux':
   expected.append(controls_offset+0x10B0)
  assert raw_hits[name]==expected
 packed = inspect_packed_copies(disk,patterns)
 assert len(packed)==35 and not any(stream['matches'] for stream in packed)
 assert controls[0x10B0:0x1130]==patterns['ActiveAux']

 class RasterMemory(list):
  def __getitem__(self,address):
   if isinstance(address,int) and self.start<=address<self.start+128:
    self.reads.append(address)
   return super().__getitem__(address)

 _,_,banks = make_context()
 memory = RasterMemory([0]*65536)
 memory.start,memory.reads = 0,[]
 memory[0x4000:0x8000] = banks[5]
 memory[0x8000:0xC000] = banks[2]
 memory[0xC000:0xC000+len(karta)] = karta
 memory[0x7FFE:0x8000] = [255,63]
 cpu = Simulator(memory)
 cpu.registers[:] = get_registers(dict(DE=0,SP=0x7FFE),None,False)
 cpu.run(start=0xC49B,stop=0x3FFF)
 memory[0x6300:0x6306] = [0,0,0,0,128,96]
 bitmap = bytes((index*47+9)&255 for index in range(6912))
 tested = []
 for phase in range(8):
  for tail in (bytes(2),bytes((0xA5,0x5A))):
   memory.start = 0xCEC3
   start = memory.start+16*phase
   memory[start+14:start+16] = tail
   memory[0x4000:0x5B00] = bitmap
   memory.reads.clear()
   cpu.registers[:] = get_registers(dict(HL=memory.start,DE=0,BC=(19<<8)|(83+phase),SP=0x7FFE),None,False)
   cpu.run(start=0xC231,stop=0x3FFF)
   assert cpu.registers[SP]==0x8000
   assert memory.reads==list(range(start,start+14))
   rendered = bytes(memory[0x4000:0x5B00])
   if not any(tail):
    original_bitmap = rendered
    assert rendered!=bitmap
   else:
    assert rendered==original_bitmap
   memory[start+14:start+16] = bytes(2)
   tested.append(dict(region='Map',phase=phase,tail_hex=tail.hex(),reads=14))

 memory[0xC000:] = [0]*0x4000
 memory[0xDADE:0xDADE+len(controls)] = controls
 memory.start = 0xEB8E
 linear = bytes((index*53+7)&255 for index in range(3072))
 destination = 0x8000+16*32+10
 for phase in range(8):
  start = memory.start+16*phase
  for tail in (bytes(2),bytes((0xA5,0x5A))):
   memory[start+14:start+16] = tail
   memory[0x8000:0x8C00] = linear
   expected = bytearray(linear)
   for row in range(8):
    for column in range(2):
     index = destination-0x8000+32*row+column
     expected[index] ^= memory[start+2*row+column]
   memory.reads.clear()
   cpu.registers[:] = get_registers(dict(DE=start,BC=(20<<8)|(80+phase),SP=0x7FFE),None,False)
   cpu.run(start=0xEAA5,stop=0xEA11)
   assert cpu.registers[SP]==0x7FFE
   assert memory.reads==list(range(start,start+16))
   assert bytes(memory[0x8000:0x8C00])==expected
   memory[start+14:start+16] = bytes(2)
   tested.append(dict(region='Controls',phase=phase,tail_hex=tail.hex(),reads=16))
 return dict(raw_pattern_hits=raw_hits,recognized_packed_streams=packed,
  runtime_copies=[dict(slot=7,bank=1,address=0xCEC3),dict(slot=23,bank=1,address=0xEB8E)],
  prepared_raster_cases=tested, controls_linear_tail_XOR_confirmed=True,
  karta_bitmap_independent_of_tail=True, independent_program_contexts=True,
  full_parent_calls_and_IRQ_executed=False, global_KARTA_tail_consumers_exhausted=False)


def archived_markers(current_payload):
 sources,_,_=load_sources()
 source=next(row for row in sources if row['member']=='awk6.trd' and row['name']=='KARTA   a')
 lines=source['content'].split(b'\r')
 with ZipFile(ARCHIVE) as archive:
  origin,compiled,_=read_entry(archive.read('awk6.trd'),b'KARTA   C')
 assert origin==0xC000
 renderer_address, renderer_end = 0xC231, 0xC325
 renderer_start_offset = renderer_address - origin
 renderer_end_offset = renderer_end - origin
 old_renderer = compiled[renderer_start_offset:renderer_end_offset]
 current_renderer = current_payload[renderer_start_offset:renderer_end_offset]
 assert len(old_renderer) == renderer_end - renderer_address
 assert old_renderer == current_renderer, 'archived marker renderer'
 renderer = dict(source='awk6.trd:KARTA.C', address=renderer_address,
  end_exclusive=renderer_end, bytes_checked=len(old_renderer),
  sha256=hashlib.sha256(old_renderer).hexdigest())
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
 return result, renderer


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


def check_space_diamond(source):
 archive = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSpace.zip'
 space, metadata = read_space_file(archive)
 memory = Memory(list(bytes(metadata['origin']) + space))
 table, diamond = 0xF546, 0xF5C6
 assert bytes(memory[diamond:diamond + 128]) == source[0x0EC3:0x0F43]
 assert space.count(source[0x0EC3:0x0F43]) == 1
 assert bytes(memory[0xF49D:0xF4AB]) == bytes.fromhex('E607 87 87 87 87 C646 5F 3EF5 CE00 57')
 assert bytes(memory[0xF4C2:0xF4DC]) == bytes.fromhex('3A0D64 BD 280C 3ABA63 BD 2806 3A6763 BD 2008 7B C680 5F 7A CE00 57')
 assert bytes(memory[0xF53B:0xF546]) == bytes.fromhex('1A AE 77 13 2C 1A AE 77 C338F4')
 assert bytes(memory[0xD5C5:0xD5DA]) == bytes.fromhex('110D64 1A 3C 281C 11BA63 1A 3C 2815 116763 1A 3C 280E')
 assert bytes(memory[0xD5F0:0xD5FF]) == bytes.fromhex('01005F 09 7C CB25 17 CB25 17 CB25 17 12')
 assert bytes(memory[0x62FB:0x6301]) == bytes.fromhex('2C 3611 2C 360A')
 targets = (0x640D, 0x63BA, 0x6367)
 for address, call in zip(targets, (0x641F, 0x63CC, 0x6379), strict=True):
  assert memory[address - 1] == 0x3E
  assert bytes(memory[call - 8:call + 3]) == bytes.fromhex('3D 67 4F 3EFF 32') + address.to_bytes(2, 'little') + bytes.fromhex('CD8362')
 cpu = Simulator(memory)

 def run(registers, stops):
  cpu.registers[:] = get_registers(registers, None, False)
  memory.writes = []
  memory.recording = True
  for _ in range(160):
   if cpu.registers[PC] in stops:
    break
   cpu.run()
  memory.recording = False
  assert cpu.registers[PC] in stops and cpu.registers[SP] == registers['SP']
  return cpu.registers[PC], memory.writes

 capture_cases = 0
 raster_cases = 0
 for index in range(25):
  record = 0xA100 + 32 * index
  # Проверка записи в первый из трёх свободных слотов выделенной цели.
  for free_mask in range(8):
   free_addresses = []
   for bit, address in enumerate(targets):
    free = free_mask & (1 << bit)
    memory[address] = 0xFF if free else (index + bit + 1) % 25
    if free:
     free_addresses.append(address)
   pc, writes = run({'^HL':record, 'SP':0xBFFE, 'PC':0xD5C5}, {0xD5DA, 0xD5FF})
   assert (pc, writes) == ((0xD5FF, [(free_addresses[0], index)]) if free_addresses else (0xD5DA, []))
   capture_cases += 1
  # Сверяем настоящие XOR при совпадении с каждым слотом, со всеми и при отсутствии цели.
  for selected in (0, 1, 2, 4, 7):
   for bit, address in enumerate(targets):
    memory[address] = index if selected & (1 << bit) else 0xFF
   for y in (14, 89):
    for phase in range(8):
     x = 84 + phase
     destination = 0x8000 + 32 * (y - 4) + (x - 4) // 8
     sprite = (diamond if selected else table) + 16 * phase
     expected = []
     for row in range(8):
      for side in range(2):
       address = destination + 32 * row + side
       original = (row * 47 + side * 79 + index) & 255
       memory[address] = original
       expected.append((address, original ^ memory[sprite + 2 * row + side]))
     _, writes = run({'HL':x, 'DE':y, 'IX':record, 'SP':0xBFFE, 'PC':0xF498}, {0xF438})
     # Записи PUSH DE лежат в отдельной рамке, к растру относятся 16 операций XOR.
     assert writes[2:] == expected, (index, selected, x, y)
     assert {address for address, _ in writes[:2]} == {0xBFFC, 0xBFFD}
     raster_cases += 1
 return dict(**metadata, archived_asset_address=diamond, current_asset_address=0xCEC3,
             matched_asset_bytes=128, archived_shape_selection=0xF4C2,
             archived_capture_slots=targets, capture_cases=capture_cases, raster_cases=raster_cases,
             first_free_slot_verified=True, raster_rows=8, role_in_space='highlight_for_selected_missile_target',
             current_character_identity_proved=False)


def check_stat_cursor(shared_image):
 class Keyboard:
  def __init__(self, port, bit):
   self.port, self.bit = port, bit

  def read_port(self, registers, port):
   return 255 ^ (1 << self.bit) if port == self.port else 255

 original = list(shared_image)+[0]*(65536-len(shared_image))
 assert bytes(original[0xDAF9:0xDB02]) == bytes.fromhex('01 00 00 CD 1E E2 CD 1B E2')
 ports = ((0xFDFE,1,'S',0,-1), (0xFEFE,2,'X',0,1),
          (0xBFFE,2,'K',-1,0), (0xBFFE,1,'L',1,0))
 observations = []
 for port, bit, key, dx, dy in ports:
  for step in (1,2,3):
   for x,y in ((0,0),(1,1),(104,56),(206,110),(207,111)):
    memory = original.copy()
    memory[0xE21C:0xE21E] = [x,y]
    memory[0xDAFA:0xDAFC] = [x,y]
    memory[0xE2C2] = step
    memory[0xDB8A] = 0x80
    memory[0xFFFE:0x10000] = [0xFF,0x3F]
    cpu = Simulator(memory)
    cpu.set_tracer(Keyboard(port,bit))
    cpu.registers[:] = get_registers(dict(SP=0xFFFE),None,False)
    cpu.run(start=0xE21B,stop=0x3FFF)
    old_bitmap = bytes(memory[0x4000:0x5800])
    cpu.registers[:] = get_registers(dict(SP=0xFFFE),None,False)
    cpu.run(start=0xDB0C,stop=0xDAF8)
    new_x, new_y = max(0,min(207,x+step*dx)), max(0,min(111,y+step*dy))
    assert memory[0xE21C:0xE21E] == [new_x,new_y] and memory[0xDAFA:0xDAFC] == [x,y]
    assert bytes(memory[0x4000:0x5800]) == old_bitmap
    assert memory[0xDB7D] == 1 and memory[0xDB8A] == 0x40

    cpu.run(start=0xDAF9,stop=0xDB0C)
    assert memory[0xDAFA:0xDAFC] == [new_x,new_y] and cpu.registers[SP] == 0xFFFE
    assert memory[0xDB7D] == 0
    updated_bitmap = bytes(memory[0x4000:0x5800])
    cpu.registers[:] = get_registers(dict(SP=0xFFFE),None,False)
    cpu.run(start=0xE21B,stop=0x3FFF)
    assert memory[0x4000:0x5800] == original[0x4000:0x5800]
    assert (updated_bitmap != old_bitmap) == ((new_x,new_y) != (x,y))
    observations.append(dict(key=key,port=port,bit=bit,step=step,old=[x,y],new=[new_x,new_y]))
 assert len(observations) == 60
 return dict(keyboard_entry=0xDB0C, erase_then_draw_entry=0xDAF9, halt_boundary=0xDAF8,
             cursor_operand=0xE21C, previous_operand=0xDAFA, observations=observations,
             IRQ_executed=False, historical_role='keyboard map cursor')


def check_demo_marker_clipping(source):
 from CheckControlsAuthorDemoHyperJump import MAIN, OBJECTS, sector_word, unpack

 archive = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenAuthor.zip'
 with ZipFile(archive) as bundle:
  scl = bundle.read('AWAKEN_D.SCL')
 assert scl[:8] == b'SINCLAIR' and int.from_bytes(scl[-4:], 'little') == sum(scl[:-4])
 main, objects = unpack(scl, MAIN), unpack(scl, OBJECTS)
 assert objects[0x8AA:0x9AA] == source[0xDC3:0xE43] + source[0xFC3:0x1043]
 assert main[0x9028:0x90A8] == source[0xEC3:0xF43]
 shared_stream_offset = 0x1C836
 assert scl[shared_stream_offset-3:shared_stream_offset+6] == bytes.fromhex('C3 00 80 48 52 6B 92 8A 44')
 assert sector_word(shared_stream_offset) == b'\x08\x1D'
 shared_end = shared_stream_offset + 0x448A
 assert scl[shared_end:shared_end+13] == b'STAT.C  C\x00\x6A\x6B\x92'
 shared_stream = unpack(scl, shared_stream_offset)
 assert len(shared_stream) == 0x926B
 directory_end = 9+14*scl[8]
 sector_position = directory_end
 stream_parts = []
 for slot in range(scl[8]):
  header = scl[9+14*slot:23+14*slot]
  logical_end = sector_position + int.from_bytes(header[11:13], 'little')
  allocation_end = sector_position + 256*header[13]
  start, end = max(sector_position, shared_stream_offset), min(allocation_end, shared_end)
  if start < end:
   stream_parts.append(dict(slot=slot, name=header[:9].decode('ascii'), scl_range=[start,end],
                            logical_end=logical_end, part_inside_logical_file=start < logical_end))
  sector_position = allocation_end
 assert stream_parts == [
  dict(slot=1, name='Demo    R', scl_range=[0x1C836,0x1FE33], logical_end=0x11BF2, part_inside_logical_file=False),
  dict(slot=2, name='Version T', scl_range=[0x1FE33,0x20CC0], logical_end=0x2209F, part_inside_logical_file=True),
 ]
 assert shared_stream[0x300:0x6A2] == objects[0x608:0x9AA]
 assert shared_stream[0x2FF] != objects[0x607] and shared_stream[0x6A2] != objects[0x9AA]
 assert shared_stream[0x5A2:0x6A2] == source[0xDC3:0xE43] + source[0xFC3:0x1043]
 nested = {offset:len(unpack(shared_stream, offset)) for offset in (0,0x6A2,0xD61,0x142C)}
 assert nested == {0:768, 0x6A2:6912, 0xD61:6912, 0x142C:659}
 shared_origin = 0x6A00
 shared_image = bytes(shared_origin) + shared_stream
 assert shared_image[0x80B3:0x80C2] == bytes.fromhex('21 00 6A 11 00 6A CD 4A FB 21 A2 70 CD 47 FB')
 assert shared_image[0xD81A:0xD81E] == shared_image[0xD835:0xD839] == bytes.fromhex('01 22 70 09')
 assert shared_image[0xE272:0xE276] == shared_image[0xE297:0xE29B] == bytes.fromhex('01 A2 6F 09')
 assert main[0x8F02:0x8F10] == bytes.fromhex('E607 87 87 87 87 C6A8 5F 3EEF CE00 57')
 assert main[0x8F36:0x8F3E] == bytes.fromhex('7B C680 5F 7A CE00 57')
 space, _ = read_space_file(ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSpace.zip')
 assert main[0x8F57:0x8FA5] == space[0x94F5:0x9543]
 assert main[0x8FA5:0x8FA8] == bytes.fromhex('C3 9D EE')

 class ObservedMemory(Memory):
  def __getitem__(self, address):
   if self.recording and isinstance(address, int) and self.asset_range[0] <= address < self.asset_range[1]:
    self.reads.append(address)
   return super().__getitem__(address)

 memory = ObservedMemory(list(bytes(0x6000) + main[:0x6000] + objects + bytes(0x4000 - len(objects))))
 memory.asset_range = (0xC8AA,0xC9AA)
 memory.recording = False
 memory[0xBFFE:0xC000] = [0xFF, 0x3F]
 cpu = Simulator(memory)
 shared_memory = ObservedMemory(list(shared_image)+[0]*(65536-len(shared_image)))
 shared_memory.asset_range = (0x6FA2,0x70A2)
 shared_memory.recording = False
 shared_memory[0xFFFE:0x10000] = [0xFF,0x3F]
 shared_cpu = Simulator(shared_memory)
 results, shared_results = [], []
 for name, entry, base, memory, cpu, stack, output, x_values, y_values in (
     ('Selected', 0xD7DC, 0xC8AA, memory, cpu, 0xBFFE, results, range(208), range(112)),
     ('Primary', 0xCD9C, 0xC92A, memory, cpu, 0xBFFE, results, range(-6, 208), range(-6, 112)),
     ('Selected', 0xE21B, 0x6FA2, shared_memory, shared_cpu, 0xFFFE, shared_results, range(208), range(112)),
     ('Primary', 0xD7C3, 0x7022, shared_memory, shared_cpu, 0xFFFE, shared_results, range(-6, 208), range(-6, 112)),
 ):
  cases, tail_reads = 0, 0
  row_counts = set()
  for y in y_values:
   for x in x_values:
    if name == 'Selected':
     x_shifted, y_shifted = x + 5, y + 5
     first_row = max(0, 8 - y_shifted)
     rows = min(7 - first_row, 120 - y_shifted)
     sides = (1,) if x_shifted < 8 else (0,) if x_shifted >= 0xD0 else (0, 1)
     memory[entry+1:entry+3] = [x, y]
    else:
     x_shifted = x
     first_row = max(0, -y)
     rows = min(7 - first_row, 112 - y)
     sides = (1,) if x < 0 else (0,) if x >= 0xC8 else (0, 1)
    phase = x_shifted & 7
    cpu.registers[:] = get_registers({'A':y & 255, 'BC':x & 255,
                                     'SP':stack, 'PC':entry}, None, False)
    memory.reads, memory.writes = [], []
    memory.recording = True
    for _ in range(220):
     if cpu.registers[PC] == 0x3FFF:
      break
     cpu.run()
    memory.recording = False
    assert (cpu.registers[PC], cpu.registers[SP]) == (0x3FFF, (stack+2)&0xFFFF), (name, x, y)
    expected = [base + 16 * phase + 2 * row + side
                for row in range(first_row, first_row + rows) for side in sides]
    assert memory.reads == expected, (name, x, y, memory.reads, expected)
    tail_reads += sum((address - base) % 16 >= 14 for address in memory.reads)
    row_counts.add(rows)
    cases += 1
  assert not tail_reads
  output.append(dict(resource=name, asset_address=base, entry=entry, cases=cases,
                      clipped_row_counts=sorted(row_counts), eighth_pair_reads=tail_reads))
 return dict(archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
             scl_sha256=hashlib.sha256(scl).hexdigest(), object_stream_offset=OBJECTS,
             object_stream_storage_bank=6, object_block_executable_bank=1,
             main_stream_offset=MAIN, active_aux_main_address=0xF028,
             matching_decompressed_bytes=384, space_raster_body_bytes_matched=78,
             second_marker_copy=dict(scl_compressed_offset=shared_stream_offset,
                 physical_sector=dict(track=29, sector_zero_based=8), packed_bytes=0x448A,
                 expanded_bytes=len(shared_stream), expanded_sha256=hashlib.sha256(shared_stream).hexdigest(),
                 physical_parts=stream_parts, nested_expanded_sizes=nested,
                 shared_objects_range=[0x608,0x9AA], shared_range=[0x300,0x6A2],
                 selected_offset=0x5A2, primary_offset=0x622,
                 stored_name='STAT.C  C', stored_origin=shared_origin,
                 clipped_renderers=shared_results, cursor_keyboard=check_stat_cursor(shared_image),
                 launch_path_executed=False),
             prepared_input_domain=True, clipped_renderers=results,
             current_global_uses_proved=False)


def main():
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'));entry=next(e for e in manifest['entries'] if e['slot']==7)
 source=(ROOT/(entry['path']+'.sectors.bin')).read_bytes();rows=0;records=[]
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 original_payload=verify_original_payload(disk,manifest,entry,source)
 assert source[0x270:0x276]==bytes.fromhex('E6 07 07 07 07 07')
 # Проверка отказа сверки при изменении первого байта маркеров только в контрольной копии.
 changed=bytearray(source);changed[RESOURCES[0][1]-0xC000]^=1
 try:verify_original_payload(disk,manifest,entry,changed)
 except AssertionError:pass
 else:raise AssertionError('Повреждённый извлечённый KARTA не обнаружен')
 archived, archived_renderer=archived_markers(source)
 structure_path='Includes/Structs/Include.inc'
 structure_bytes=(ROOT/structure_path).read_bytes()
 fields=current_phase_fields(structure_bytes.decode('utf-8-sig'))
 for name,address in RESOURCES:
  data=source[address-0xC000:address-0xC000+128];assert len(data)==128
  archived_data,provenance=archived[name];assert data==archived_data
  path='Source/Map/Resources/Marker'+name+'.asm';current=(ROOT/path).read_bytes()
  # Сверка текущих физических инициализаторов с исходными байтами KARTA.
  assert current_resource_bytes(current.decode('utf-8-sig'),name,address)==data,(path,'current source bytes')
  visible_phases=[]
  # Проверка каждой двухбайтовой строки относительно нулевой фазы, включая сохранённый конец.
  for phase in range(8):
   for row in range(8):
    base=int.from_bytes(data[2*row:2*row+2],'big');actual=int.from_bytes(data[phase*16+2*row:phase*16+2*row+2],'big')
    assert actual==base>>phase,(name,phase,row);rows+=1
   assert data[phase*16+14:phase*16+16]==bytes(2)
   visible=data[phase*16:phase*16+14]
   pairs=[visible[i:i+2] for i in range(0,14,2)]
   assert pairs==pairs[::-1]
   visible_phases.append(visible)
  # Удаление пары нарушает исходную адресацию, которая умножает номер фазы на 16.
  compact=b''.join(visible_phases)
  assert compact[:14]==visible_phases[0]
  assert all(compact[phase*16:phase*16+14]!=visible_phases[phase] for phase in range(1,7))
  assert len(compact)==8*14 and 7*16==len(compact)
  records.append(dict(name=name,address=address,sha256=hashlib.sha256(data).hexdigest(),archived_provenance=provenance,
   original_disk_offset=entry['offset']+address-0xC000,
   current_source_path=path,current_source_sha256=hashlib.sha256(current).hexdigest(),current_initializer_bytes_matched=True))
 report=dict(passed=True,resources=records,bytes_checked=768,phase_records=48,row_words_checked=rows,
  method='all_original_marker_phase_words_against_independent_16_bit_right_shifts',
  renderer_reads_seven_rows=True,preserved_unknown_tail_bytes=96,global_tail_purpose_proved=False,
  centred_vertical_phase_symmetry_count=48,
  compacted_phase_control=dict(phase_0_preserved=6, phase_1_to_6_changed=36, phase_7_starts_outside_resource=6),
  source_archive_sha256=ARCHIVE_SHA256,all_authored_DB_bytes_matched=True,
  exact_archived_compiled_marker_block_matched=True,
  exact_archived_renderer=archived_renderer,
  space_target_diamond=check_space_diamond(source),
  author_demo_clipping=check_demo_marker_clipping(source),
  current_diamond_consumers=compare_current_diamond_consumers(disk,manifest,source),
  original_disk_sha256=manifest['sha256'],original_KARTA_payload=original_payload,
  altered_extracted_marker_byte_rejected=True,
  source_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
  current_initializer_bytes_checked=768,current_phase_records_checked=48,
  current_structure_path=structure_path,current_structure_sha256=hashlib.sha256(structure_bytes).hexdigest(),
  current_structure_fields=fields,current_literal_source_layout_checked=True,
  current_source_check_scope='strict_literal_declarations_only_not_assembler_or_include_placement_proof',
  native_execution=False,assembly_executed=False,semantic_completeness_proved=False)
 (ROOT/'Tools/Disasm/Reports/MarkerSpriteResourcesVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps({k:v for k,v in report.items() if k!='resources'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
