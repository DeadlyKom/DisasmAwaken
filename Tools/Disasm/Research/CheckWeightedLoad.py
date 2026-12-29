"""Оригинальная сумма с выбранной строкой, двумя таблицами весов и необязательным полем."""
from pathlib import Path
import hashlib,sys,json,random
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1'),str(ROOT/'Tools/Disasm/Research')]
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers,A,F,B,C,D,E,H,L,SP
from CheckMatrixKey import add_flags
from CheckGeometryReturnEntries import Memory


def reference(mem,index):
 total=0;target=(0x9852+2*index)&65535
 for i in range(30):
  address=0x9852+2*i;q=(mem[address]&127)+int(address==target);unit=mem[0x94FA+i]
  if (unit-1)&128:value=q
  elif unit==1:value=q>>4
  else:value=0
  total=(total+value)&255
 for table,values,count in ((0x95F1,0x988E,30),(0x9633,0x98F6,14)):
  for i in range(count):
   raw=mem[values+i];weight=raw if raw<128 else raw^255
   total=(total+weight*mem[table+2*i])&255
 option=mem[0x984A]
 if option==255:extra=0;hl=0x964F;de=0x9904
 else:
  shift=((option<<2)|(option>>6))&255;offset=(shift+option)&255
  hl=0x9829+offset;de=offset;extra=mem[hl]
 return (total+extra)&255,add_flags(extra,total),total,hl,de


def own_writes(mem,index,push_address):
 # Расчёт всех собственных записей, отдельно от итоговой арифметической суммы.
 target=(0x9852+2*index)&65535
 writes=[(0xC884,target&255),(0xC885,target>>8)]
 for i in range(30):
  pointer=0x94FA+i
  writes.extend(((push_address,pointer&255),(push_address+1,pointer>>8)))
 for operand,base,count in ((0xC8BF,0x988E,30),(0xC8E1,0x98F6,14)):
  for i in range(count):
   raw=mem[base+i];writes.append((operand,raw if raw<128 else raw^255))
 return writes


def check_table_bindings(original):
    """Числа в командах LANG и границы соответствующих наборов STATIONF."""
    import re
    from WeightedLoadFacts import ROW_OPERANDS, name_table_operand
    constants = (ROOT/'Includes/Const/Include.inc').read_text('utf8')
    known = {}
    for group in ('WeightedLoadConst', 'TradeTableConst'):
        part = constants.split('module '+group+'\n')[1].split('endmodule')[0]
        for field, value in re.findall(r'^(\w+) +equ +#([0-9A-Fa-f]+) ', part, re.M):
            known[group+'.'+field] = int(value,16)
    text, = (r for r in json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
             if r['name']=='Text')
    checked = set()
    for first, last, name in ((0xC4EF,0xC51A,'CheckThresholdSet30'), (0xC596,0xC5A9,'CheckThresholdSet14'),
                              (0xC86F,0xC900,'ComputeWeightedLoad')):
        rows = [op for op in text['instructions'] if first <= op['address'] < last]
        source = (ROOT/'Source/Text'/(name+'.asm')).read_text('utf8')
        commands = [line.split(';')[0].strip() for line in source.splitlines()]
        commands = [op for op in commands if op and not op.lower().startswith(('module ', 'endmodule'))]
        for row, command in zip(rows, commands, strict=True):
            pc = row['address']
            assert row['slot'] == 5 and pc-row['offset'] == 0xC000
            raw = bytes.fromhex(row['hex'])
            assert original[pc:pc+len(raw)] == raw
            if pc in ROW_OPERANDS:
                old = row['operation'].replace(',', ', ')
                new = name_table_operand(pc, old)
                assert new != old and command.endswith(new) and known[new.split()[-1]] == raw[1]
                checked.add(pc)
    assert len(checked) == 7 and checked == ROW_OPERANDS.keys()
    assert known['WeightedLoadConst.CargoRows'] == (0x988E-0x9852)//2 == 0x9518-0x94FA
    assert known['WeightedLoadConst.EquipmentRows'] == 0x98AC-0x988E == (0x962C-0x95F0)//2
    assert known['WeightedLoadConst.SecondRows'] == 0x9904-0x98F6 == (0x964E-0x9632)//2
    return len(checked)


def check_double_reads(original, initial):
    """Один байт используется как количество с инверсией и как полная добавка."""
    from skoolkit.simutils import PC

    class Trace(Memory):
        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.recording and isinstance(address, int) and 0x98F6 <= address < 0x9906:
                self.reads.append((self.registers[PC], address, value))
            return value

    ram = Trace(65536)
    cpu = Simulator(ram)
    ram.registers = cpu.registers
    # Исходные четырнадцать кодов FF имеют нулевые количества, выбор груза отключён индексом FFFF.
    assert original[0x984A] == 0xFF and original[0x98F6:0x9904] == bytes([255])*14
    base = reference(original, 0xFFFF)[0]
    groups = []
    cases = 0
    for i in range(16):
        addr = 0x98F6+i
        codes = [k for k in range(255) if 0x9829 + ((5*k + (k >> 6)) & 255) == addr]
        weight = original[0x9633+2*i] if i < 14 else 0
        # При FF в коде скиммера остаётся только первый путь через таблицу количеств.
        for k in [255] + codes:
            for byte in range(256):
                ram[:] = original
                ram[0x984A], ram[addr] = k, byte
                ram[0x7FFE:0x8000] = bytes([255,63])
                cpu.registers[:] = initial
                cpu.registers[H] = cpu.registers[L] = 255
                expected = [(0xC8D2, a, ram[a]) for a in range(0x98F6, 0x9904)]
                if k != 255:
                    expected.append((0xC8FD, addr, byte))
                ram.reads, ram.writes = [], []
                ram.recording = True
                cpu.run(start=0xC86F, stop=0x3FFF)
                ram.recording = False
                assert ram.reads == expected
                contribution = weight * min(byte, 255-byte)
                extra = 0 if k == 255 else byte
                assert cpu.registers[C] == (base + contribution) & 255
                assert cpu.registers[A] == (base + contribution + extra) & 255
                if k != 255 and weight == 1 and byte >= 128:
                    assert cpu.registers[A] == (base - 1) & 255
                cases += 1
        if codes:
            groups.append(dict(offset=i, address=addr, factor=weight, skimmer_codes=codes))
    assert [g['offset'] for g in groups] == [0,4,5,9,10,14,15]
    assert cases == (16+19)*256
    return dict(cases=cases, baseline=base, controlled_skimmer_index=True, groups=groups,
                weight_and_raw_byte=14*256, raw_byte_only=5*256, without_extra=16*256)


def main():
 manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text('utf-8'))
 sources={e['slot']:(ROOT/(e['path']+'.sectors.bin')).read_bytes() for e in manifest['entries'] if e['slot'] in (4,5)}
 original=bytearray(65536);original[0x6000:]=sources[4];original[0xC000:0xC000+len(sources[5])]=sources[5]
 # Проверка физических байтов обоих файлов и полного оригинального образа.
 disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
 assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
 for slot,data in sources.items():
  e=next(e for e in manifest['entries'] if e['slot']==slot)
  assert data==disk[e['offset']:e['offset']+e['allocated_length']]
  assert hashlib.sha256(data).hexdigest()==e['sectors_sha256']
 # Проверка наблюдателя реальной инструкцией записи CPU.
 probe=Memory(65536);probe[0x4000:0x4003]=bytes.fromhex('320070')
 cpu=Simulator(probe);cpu.registers[24]=0x4000;probe.recording=True;cpu.run()
 assert probe.writes==[(0x7000,0)]
 memory=Memory(65536);memory[:]=original;simulator=Simulator(memory);rng=random.Random(0xC86F)
 initial=get_registers({'SP':0x7FFE,'DE':0x247A,'BC':0x36C9,'IX':0xB000,'IY':0x5C3A,
  '^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF},None,False)
 cases=wrapper_cases=0
 # Проверка всех байтов категорий и необязательного индекса, включая старшие биты вращения.
 for case in range(512):
  memory[:]=original
  for address in list(range(0x94FA,0x9518))+list(range(0x95F1,0x9650))+list(range(0x9829,0x9904)):
   memory[address]=rng.randrange(256)
  for i in range(30):memory[0x94FA+i]=case&255
  # Создание ограниченных множителей для быстрого охвата всех категорий и знаковых весов.
  for base,count in ((0x95F1,30),(0x9633,14)):
   for i in range(count):memory[base+2*i]=(case+i)%4
  if case%32==0:
   for base,count in ((0x95F1,30),(0x9633,14)):
    for i in range(count):memory[base+2*i]=255
  memory[0x984A]=case&255;index=(case%33) if case<256 else (case*193)&65535
  expected=reference(memory,index);simulator.registers[:]=initial;r=simulator.registers;r[H],r[L]=index>>8,index&255
  memory[0x7FFE:0x8000]=bytes([255,63]);expected_writes=own_writes(memory,index,0x7FFC)
  memory.writes.clear();memory.recording=True;simulator.run(start=0xC86F,stop=0x3FFF);memory.recording=False
  assert memory.writes==expected_writes
  assert memory[0x7FFE:0x8000]==bytes([255,63])
  value,flags,total,hl,de=expected
  assert (r[A],r[F],r[C],r[H]*256+r[L],r[D]*256+r[E])==(value,flags,total,hl,de),(case,expected,list(r))
  assert r[B]==0 and r[SP]==0x8000 and r[8:12]==initial[8:12] and r[18:24]==initial[18:24]
  assert memory[0xC884]+256*memory[0xC885]==(0x9852+2*index)&65535
  for operand,source in ((0xC8BF,0x98AB),(0xC8E1,0x9903)):
   byte=memory[source];assert memory[operand]==(byte if byte<128 else byte^255)
  cases+=1
  # Проверка реальной суффиксной обёртки с обрезанием индекса и повторным использованием его слова.
  expected=reference(memory,index&255)
  expected_writes=[(0x7FFA,0xE5),(0x7FFB,0xC5)]+own_writes(memory,index&255,0x7FF8)
  simulator.registers[:]=initial;r=simulator.registers;r[SP]=0x7FFA
  memory[0x7FFA:0x7FFE]=index.to_bytes(2,'little')+bytes([255,63])
  memory.writes.clear();memory.recording=True;simulator.run(start=0xC5DF,stop=0x3FFF);memory.recording=False
  value,flags,total,hl,de=expected
  assert (r[A],r[F],r[C],r[H]*256+r[L],r[D]*256+r[E],r[B],r[SP])==(value,flags,total,hl,value,0,0x7FFE)
  assert r[8:12]==initial[8:12] and r[18:24]==initial[18:24]
  assert memory.writes==expected_writes
  assert memory[0x7FFC:0x7FFE]==bytes([255,63])
  assert memory[0x7FFA:0x7FFC]==bytes([0xE5,0xC5])
  wrapper_cases+=1
 bindings=check_table_bindings(original)
 double_reads=check_double_reads(original,initial)
 report=dict(passed=True,table_bindings=bindings,order3=double_reads,method='original_three_table_weighted_sum_with_selected_row_and_rotated_option',cases=cases,
  all_category_bytes=True,all_option_bytes=True,weights_use_complement_not_absolute_value=True,
  wrapper_cases=wrapper_cases,exact_CPU_write_sequence_checked=True,
  direct_own_writes=106,wrapper_own_writes=108,wrapper_consumed_index_word_overwritten_by_CALL=True,
  original_return_words_preserved=True,physical_disk_and_sector_hashes_checked=True,
  CPU_write_watch_positive_control=True,full_R_proved=False,
  full_table_index_register_cartesian_product_checked=False,
  native_execution=False,irq_executed=False,assembly_executed=False)
 (ROOT/'Tools/Disasm/Reports/WeightedLoadVerification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
 print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
