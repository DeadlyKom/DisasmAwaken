"""Оригинальный разбор необязательного индекса и точки, остановка до выбранного обработчика."""
from pathlib import Path
import hashlib,sys,json
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP
from CheckGlyphRenderer import compare_flags
from CheckGeometryReturnEntries import Memory


def inspect_default_continuations():
    """Прямые входы LANG и исходный парсер до получателя, без сборки.

    Документация: ../../../Docs/FieldSuffix.md#продолжения-установленных-вызывающих-процедур
    """
    import re
    from SourcePresentation import instructions
    from skoolkit.simutils import PC

    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = hashlib.sha256(disk).hexdigest()
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for region in json.loads(flow_bytes)
            if region['name'] == 'Text' for row in region['instructions']}
    functions = json.loads((reports / 'Functions.json').read_bytes())
    symbols = json.loads((reports / 'Symbols.json').read_bytes())
    parser = symbols['Text.ParseFieldSuffix.Entry']
    dispatch = symbols['Text.DispatchToken.Entry']
    # Проверка происхождения всех зарегистрированных инструкций LANG.
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        physical = entries[row['slot']]['offset'] + row['offset']
        assert disk[physical:physical + len(raw)] == raw
    calls = [row for row in code.values()
             if re.fullmatch(r'(?:JP|CALL) #C7EE', row['operation'])]
    assert parser == 0xC7EE and len(calls) == 14
    continuations = []
    cases = []
    for row in sorted(calls, key=lambda row: row['address']):
        pc = row['address']
        assert row['operation'] == 'JP #C7EE'
        load = code[pc - 3]
        match = re.fullmatch(r'LD HL,#([0-9A-F]{4})', load['operation'])
        assert match
        target = int(match[1], 16)
        assert target == pc + 3 and target in code
        owner = next(item for item in functions if item['region'] == 'Text'
                     and item['slot'] == row['slot']
                     and item['offset'] <= row['offset'] < item['end_offset'])
        rows = sorted((item for item in code.values() if item['slot'] == owner['slot']
                       and owner['offset'] <= item['offset'] < owner['end_offset']),
                      key=lambda item: item['offset'])
        source = instructions((ROOT / owner['path']).read_text(encoding='utf-8-sig'))
        assert len(source) == len(rows)
        index = next(i for i, item in enumerate(rows) if item['address'] == pc)
        assert source[index] == 'JP @Text.ParseFieldSuffix.Entry'
        name = re.fullmatch(r'LD HL,\s*@([A-Za-z0-9_.]+)', source[index - 1])
        assert name and name[1].startswith('Text.') and symbols[name[1]] == target
        continuations.append(dict(tail_jump=pc, load_HL=pc - 3, target=target,
                                  target_name=name[1], path=owner['path']))
        # Исполнение исходной пары загрузки и JP, затем парсера на подготовленном контексте.
        for text, has_suffix, expected_index in ((b';', False, 2),
                                                  (b'2;', False, 1),
                                                  (b'2.c', True, 1)):
            memory = Memory(65536)
            entry = entries[5]
            memory[0xC000:0xC000 + entry['length']] = disk[entry['offset']:entry['offset'] + entry['length']]
            memory[0xB000:0xB000 + len(text)] = text
            memory[0x7FFE:0x8000] = bytes.fromhex('EFBE')
            cpu = Simulator(memory, {
                'PC': pc - 3, 'SP': 0x7FFE, 'HL': 0, 'DE': 0xB100,
                'BC': 0xA702, 'IX': 0xB000, '^BC': 0x03BE})
            memory.recording = True
            stop = dispatch if has_suffix else target
            executed = []
            for _ in range(200):
                if cpu.registers[PC] == stop:
                    break
                executed.append(cpu.registers[PC])
                assert cpu.registers[PC] in code
                cpu.run()
            else:
                raise AssertionError(('Не достигнуто продолжение', pc, text))
            assert executed[:2] == [pc - 3, pc]
            assert bytes(memory[0xC804:0xC806]) == target.to_bytes(2, 'little')
            operand_writes = [(address, value) for address, value in memory.writes
                              if address in (0xC804, 0xC805)]
            assert sorted(operand_writes) == [(0xC804, target & 255), (0xC805, target >> 8)]
            assert bytes(memory[0x7FFE:0x8000]) == bytes.fromhex('EFBE')
            assert cpu.registers[SP] == (0x7FFC if has_suffix else 0x7FFE)
            if has_suffix:
                assert bytes(memory[0x7FFC:0x7FFE]) == expected_index.to_bytes(2, 'little')
            else:
                assert (cpu.registers[H] << 8) | cpu.registers[L] == expected_index
            # Проверка областей всех записей до входа получателя, включая временные кадры.
            assert all(address in (0xC804, 0xC805) or 0x7FF6 <= address < 0x7FFE
                       for address, value in memory.writes)
            cases.append(dict(tail_jump=pc, text_hex=text.hex(), suffix=has_suffix,
                              stopped_before=stop, instructions=len(executed),
                              original_return_word_preserved=True))
    assert len({row['target'] for row in continuations}) == 14
    return dict(passed=True, original_disk_sha256=digest,
                control_flow_sha256=hashlib.sha256(flow_bytes).hexdigest(),
                checked_Text_instructions=len(code), continuations=continuations,
                cases=cases, prepared_cases=42,
                caller_prefix_before_load_HL_executed=False,
                dispatch_or_continuation_body_executed=False,
                indirect_or_generated_callers_exhausted=False,
                CPU_executed=True, IRQ_executed=False,
                assembly_executed=False, native_execution=False)


def main():
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
 entry=next(e for e in manifest['entries'] if e['slot']==5)
 source=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
 # Проверка физических байтов перед исполнением модели.
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 assert source==disk[entry['offset']:entry['offset']+entry['allocated_length']]
 assert hashlib.sha256(source).hexdigest()==entry['sectors_sha256']
 # Проверка наблюдателя положительным примером записи настоящего CPU.
 probe=Memory(65536);probe[0x4000:0x4003]=bytes.fromhex('320070')
 cpu=Simulator(probe);cpu.registers[24]=0x4000;probe.recording=True;cpu.run()
 assert probe.writes==[(0x7000,0)]
 memory=Memory(65536);memory[0xC000:0xC000+len(source)]=source
 simulator=Simulator(memory)
 initial=get_registers({'SP':0x7FFE,'HL':0x9F00,'DE':0xB100,'BC':0xA75D,
  'IX':0xB000,'IY':0x5C3A,'^HL':0x369C,'^DE':0x47AD,'^BC':0x03BE,'^AF':0x69CF},None,False)
 counts={'first_byte':0,'decimal':0,'suffix':0,'short_boundaries':0}
 def run(text,digits,number,kind):
  memory.recording=False
  simulator.registers[:]=initial;r=simulator.registers
  seed=sum(counts.values())
  r[14],r[15],r[26],r[27]=(seed>>8)&255,seed&255,seed&1,seed%3
  saved=list(r)
  memory[0xB000:0xB010]=bytes(16);memory[0xB000:0xB000+len(text)]=text
  memory[0x7FFE:0x8000]=bytes([255,63])
  index=(number-1)&65535 if digits else 0x5D
  cursor=digits
  suffix=text[cursor]==46
  # Проверка исходного потока до банка диспетчера либо до самомодифицированного перехода.
  r[24]=0xC7EE
  memory.writes.clear();memory.recording=True
  steps=0
  while r[24] not in (0xC7DA,0x9F00):
   simulator.opcodes[memory[r[24]]]()
   steps+=1
   assert steps<300
  memory.recording=False
  # Расчёт всех собственных записей до входа диспетчера либо продолжения.
  expected=[(0xC804,0),(0xC805,159)]
  if digits:
   expected.extend(((0x7FFC,0x5D),(0x7FFD,0xA7),(0x7FFA,0),(0x7FFB,0xB1),
                    (0x7FF8,0x0B),(0x7FF9,0xC8)))
   if digits>1:
    expected.extend(((0x7FF6,2*(text[digits-2]-48)),(0x7FF7,0)))
    for position in range(digits-3,-1,-1):
     expected.extend(((0x7FF6,text[position]-48),(0x7FF7,0)))
  if suffix:expected.extend(((0x7FFC,index&255),(0x7FFD,index>>8)))
  assert memory.writes==expected,(text,memory.writes,expected)
  assert memory[0x7FFE:0x8000]==bytes([255,63])
  assert all(r[i]==saved[i] for i in (14,26,27)) and r[15]&128==saved[15]&128
  assert memory[0xC804:0xC806]==bytes([0,159])
  assert r[10:12]==initial[10:12] and r[16:24]==initial[16:24]
  if suffix:
   assert (r[24],r[H]*256+r[L],r[D]*256+r[E],r[B],r[C],r[A],r[F],r[SP])==(0xC7DA,0xB100,index,3,0x5D,text[cursor+1],compare_flags(46,46),0x7FFC), (text, list(r))
   assert memory[0x7FFC]+256*memory[0x7FFD]==index
   cursor+=2;counts['suffix']+=1
  else:
   assert r[24]==0x9F00 and r[H]*256+r[L]==index and r[D]*256+r[E]==0xB100
   assert r[B]*256+r[C]==0xA75D and r[SP]==0x7FFE
   limit=46 if digits else (48 if text[0]<48 else 58)
   assert r[A]==text[cursor] and r[F]==compare_flags(text[cursor],limit)
  assert r[10]*256+r[11]==0x5C3A and r[8]*256+r[9]==0xB000+cursor
  counts[kind]+=1
 # Проверка всех начальных байтов, включая точку, цифры и недопустимые символы.
 for first in range(256):
  digit=48<=first<58
  run(bytes([first,33,13]),int(digit),first-48 if digit else 0,'first_byte')
 # Проверка 00000..99999 с точкой и без, переполнение слова и декремент нуля сохраняются.
 for number in range(100000):
  digits=str(number).zfill(5).encode()
  for tail in (b'.c',b'!'):
   run(digits+tail+b'\r',5,number&65535,'decimal')
 # Проверка коротких чисел на границах десятичного порядка с точкой и без неё.
 for width in (2,3,4):
  for number in (0,1,10**width-1):
   digits=str(number).zfill(width).encode()
   for tail in (b'.c',b'!'):run(digits+tail+bytes([13]),width,number,'short_boundaries')
 report=dict(passed=True,method='original_suffix_parser_and_decimal_reader_until_tail_target',cases=counts,
  physical_disk_and_sector_hashes_checked=True,exact_CPU_write_sequence_checked=True,
  CPU_write_watch_positive_control=True,stack_bus_cycle_order_verified=False,
  preserved_return_word=True,I_IFF_IM_and_R_bit7_checked=True,
  arbitrary_pointer_or_stack_addresses_checked=False,full_joint_register_product_checked=False,
  dispatch_or_field_handler_executed=False,decimal_reader_stubbed=False,irq_executed=False,
  native_execution=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/FieldSuffixVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
