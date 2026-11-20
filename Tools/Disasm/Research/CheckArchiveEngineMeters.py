"""Сверка растров и покадрового заполнения индикаторов ENGINE."""
import json

from CheckArchiveEngineStartup import ENGINE, RETURN, STACK, call, enter_call, init_prefix
from CheckFighterArchiveConsumer import word
from CheckStationFlightCycle import DISK, put, run_to
from TraceFlight import A, ROOT, SP
from skoolkit.simutils import D, E, H, L


def screen_offset(y, column):
    return ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | column


def check_rows(cpu):
    registers = cpu.registers
    for y in range(192):
        for column in range(32):
            address = 0xC000 + screen_offset(y, column)
            registers[D], registers[E] = divmod(address, 256)
            call(cpu, 0x501E)
            expected = 0xC000 + screen_offset(y + 1, column)
            assert registers[D] * 256 + registers[E] == expected
    return 192 * 32


def check_row_contract():
    """Полный DE и три пути, ../../../Docs/ArchiveEngineMeters.md#полный-договор-перехода-строки."""
    from collections import Counter
    from hashlib import sha256
    from CheckArchiveEngineSource import ARCHIVE, DISK_OFFSET, ORIGIN, PHYSICAL_SIZE, compare_source
    from CheckMusic import Simulator, get_registers, PC
    raw=(ARCHIVE/'46_ENGINE.C.sectors.bin').read_bytes()
    assert raw==DISK[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE] and ENGINE==raw[:len(ENGINE)]
    assert compare_source(raw)==(1325,653)
    code=bytes.fromhex('147AE607C07BC6205FD87AD60857C9')
    assert raw[0x501E-ORIGIN:0x502D-ORIGIN]==code
    memory=[0]*65536;memory[ORIGIN:ORIGIN+len(raw)]=raw
    memory[0x7F40:0x7F42]=[0xFF,0x3F];before=memory.copy()
    cpu=Simulator(memory);initial=get_registers(dict(PC=0x501E,SP=0x7F40,
        IX=0x2468,IY=0x5C3A,**{'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0}),None,False)
    outcomes=Counter()
    for address in range(65536):
        high,low=divmod(address,256);next_high=(high+1)&255
        # Независимый выбор конечной формулы и флагов для трёх исходных выходов.
        if next_high&7:
            kind='same_character_row';value=next_high&7
            result=next_high*256+low
            flags=0x10|(4 if value.bit_count()%2==0 else 0)
            m1,tstates=4,26
        elif low>=224:
            kind='next_screen_third';value=(low+32)&255
            result=next_high*256+value
            flags=(value&0x28)|(0x40 if value==0 else 0)|1
            m1,tstates=8,46
        else:
            kind='next_character_row';value=(next_high-8)&255
            result=value*256+low+32
            flags=(value&0xA8)|(0x40 if value==0 else 0)|2|int(next_high<8)
            flags|=(next_high^8^value)&0x10
            flags|=4 if ((next_high^8)&(next_high^value)&128) else 0
            m1,tstates=12,65
        initial[0]=(address*73)&255;initial[1]=(address*29)&255
        initial[2:8]=[(address*37)&255,(address*53)&255,high,low,
                      (address*61)&255,(address*79)&255]
        initial[14]=address&255;initial[15]=(address*73)&255
        initial[26]=address&1;initial[27]=address%3
        cpu.registers[:]=initial;r=cpu.registers
        for _ in range(16):
            if r[PC]==0x3FFF:break
            cpu.run()
        else:raise AssertionError(('Нет возврата',address))
        assert (r[D]*256+r[E],r[0],r[1],r[SP])==(result,value,flags,0x7F42),(address,kind)
        for index in (2,3,6,7,*range(8,12),14,*range(16,24),26,27):assert r[index]==initial[index]
        assert r[15]==((initial[15]&128)|((initial[15]+m1)&127))
        assert r[25]-initial[25]==tstates
        assert result&31==address&31
        outcomes[kind]+=1
    assert dict(outcomes)=={'same_character_row':57344,'next_character_row':7168,'next_screen_third':1024}
    assert memory==before
    report=dict(passed=True,cases=65536,original_engine_sha256=sha256(raw).hexdigest(),
        original_engine_matches_disk=True,own_original_instruction_bytes_checked=len(code),outcomes=dict(outcomes),
        exact_DE_AF_SP_R_and_base_T_checked=True,preserved_registers_checked=True,
        unchanged_memory_checked=True,column_low_five_bits_preserved=True,
        IFF0_and_IFF1_without_interrupt_requests_checked=True,
        scope='Все 65536 входных DE, исходные 501E..502C, подготовленный возврат 3FFF и стек 7F40. Входные A/F варьируются, их полный совместный домен не перебирается. Без IRQ/NMI, аппаратных задержек памяти и полного вывода индикаторов.',
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ArchiveMeterRowContractVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2));return report


def check_bitmap_contract():
    """150 байтов с рамкой вызовов, ../../../Docs/ArchiveEngineMeters.md#договор-копирования-рамки-индикатора."""
    from collections import Counter
    from hashlib import sha256
    from CheckArchiveEngineSource import ARCHIVE, DISK_OFFSET, ORIGIN, PHYSICAL_SIZE, compare_source
    from CheckArchiveViewportRows import Writes
    from CheckMusic import Simulator, get_registers, PC
    raw=(ARCHIVE/'46_ENGINE.C.sectors.bin').read_bytes()
    assert raw==DISK[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    assert compare_source(raw)==(1325,653)
    code=bytes.fromhex('060AC5D5010F00EDB0D1C1CD1E5010F2C9')
    assert raw[0x4CC6-ORIGIN:0x4CD7-ORIGIN]==code
    sources=(0x4D4F,0x4DE5,0x4E7B,0x4F11)
    bases=[]
    for pattern in (0,255):
        base=[0]*65536;base[ORIGIN:ORIGIN+len(raw)]=raw
        base[0xC000:0xDB00]=[((index*43+13)&255)^pattern for index in range(0x1B00)]
        base[0x7F40:0x7F42]=[0xFF,0x3F];bases.append(base)
    profiles={(sources[0],y,column,pattern) for y in range(183) for column in range(18) for pattern in range(2)}
    profiles.update((source,y,column,pattern) for source in sources[1:]
                    for y in (7,15,55,63,182) for column in (0,17) for pattern in range(2))
    cases=0;m1_values=set();t_values=set()
    initial=get_registers(dict(PC=0x4CC6,SP=0x7F40,IX=0x2468,IY=0x5C3A,
        **{'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0}),None,False)
    for source,y,column,pattern in sorted(profiles):
        memory=Writes(bases[pattern]);wanted=list(memory);wanted_writes=[]
        initial[0]=(cases*73)&255;initial[1]=(cases*29)&255
        initial[2]=(cases*37)&255;initial[3]=(cases*53)&255
        initial[4:8]=[*divmod(0xC000+screen_offset(y,column),256),*divmod(source,256)]
        initial[14]=cases&255;initial[15]=(cases*73)&255;initial[26]=cases&1;initial[27]=cases%3
        row_m1=row_t=0;last_a=last_f=0
        def write(address,value):wanted[address]=value;wanted_writes.append((address,value))
        # Независимая укладка десяти строк по координатам ULA и явная модель временной рамки.
        for row in range(10):
            address=0xC000+screen_offset(y+row,column)
            high,low=divmod(address,256);next_high=(high+1)&255
            write(0x7F3E,initial[3]);write(0x7F3F,10-row)
            write(0x7F3C,low);write(0x7F3D,high)
            for offset in range(15):write(address+offset,memory[source+15*row+offset])
            write(0x7F3E,0xD4);write(0x7F3F,0x4C)
            if (y+row)&7!=7:
                last_a=next_high&7;last_f=0x10|(4 if last_a.bit_count()%2==0 else 0)
                row_m1+=4;row_t+=26
            elif (y+row)&63==63:
                last_a=(low+32)&255;last_f=(last_a&0x28)|(0x40 if last_a==0 else 0)|1
                row_m1+=8;row_t+=46
            else:
                last_a=(next_high-8)&255
                last_f=(last_a&0xA8)|2|((next_high^8^last_a)&0x10)
                row_m1+=12;row_t+=65
        cpu=Simulator(memory,config={'fast_ldir':False,'fast_djnz':False})
        cpu.registers[:]=initial;memory.recording=True;memory.writes=[];r=cpu.registers
        for _ in range(400):
            if r[PC]==0x3FFF:break
            cpu.run()
        else:raise AssertionError(('Нет возврата',source,y,column,pattern))
        assert list(memory)==wanted and Counter(memory.writes)==Counter(wanted_writes),(source,y,column,pattern)
        assert len(memory.writes)==210
        assert (r[H]*256+r[L],r[D]*256+r[E],r[2],r[3],r[0],r[1],r[SP])==(
            source+150,0xC000+screen_offset(y+10,column),0,initial[3],last_a,last_f,0x7F42)
        for index in (*range(8,12),14,*range(16,24),26,27):assert r[index]==initial[index]
        m1=372+row_m1;tstates=3932+row_t
        assert r[15]==((initial[15]&128)|((initial[15]+m1)&127))
        assert r[25]-initial[25]==tstates
        m1_values.add(m1);t_values.add(tstates);cases+=1
    assert cases==6648
    report=dict(passed=True,cases=cases,original_engine_sha256=sha256(raw).hexdigest(),
        original_engine_matches_disk=True,own_original_instruction_bytes_checked=len(code),
        all_valid_bitmap_starts_for_first_template=dict(y_inclusive=[0,182],column_inclusive=[0,17]),
        physical_source_addresses=list(sources),background_patterns=2,
        exact_RAM_write_values_and_multiplicity_checked=True,byte_writes_per_call=210,
        bitmap_byte_writes_per_call=150,stack_byte_writes_per_call=60,
        max_stack_depth_below_entry_SP=4,main_preserved_registers_SP_R_and_base_T_checked=True,
        M1_formula='372+sum(NextMeterRow_M1)',base_T_formula='3932+sum(NextMeterRow_base_T)',
        observed_M1_values=sorted(m1_values),observed_base_T_values=sorted(t_values),
        scope='Исходный 4CC6..4CD6 с настоящим NextMeterRow, стек 7F40, подготовленный экран C000 и четыре исходных шаблона. Полный домен положений проверен для первого шаблона, остальные проверены на выбранных границах. Без IRQ/NMI, задержек памяти, селектора страниц и полного InitializeMeters.',
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ArchiveMeterBitmapContractVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2));return report


def check_templates(cpu):
    memory, registers = cpu.memory, cpu.registers
    image = [ENGINE[offset:offset + 150] for offset in (0xD4F, 0xDE5, 0xE7B, 0xF11)]
    assert len({image[0], image[1]}) == 2 and image[0] == image[2] and image[1] == image[3]
    assert all(data[:15] == data[-15:] == b'\xFF' * 15 for data in image)
    for y in range(1, 9):
        left, right = (image[i][15 * y:15 * (y + 1)] for i in (0, 3))
        assert left[:5] == right[10:] and left[5:] == right[:10] == bytes(10)

    expected = bytearray((index * 43 + 13) & 255 for index in range(0x4000))
    memory.banks[7][:] = expected
    for column, template in ((0, image[0]), (17, image[3])):
        for index in range(10):
            offset = screen_offset(15 + index, column)
            expected[offset:offset + 15] = template[15 * index:15 * (index + 1)]
        attr = 0x1840 + column
        expected[attr:attr + 15] = b'\x14' * 15
    sources = []

    def observe(pc):
        if pc == 0x4CCD:
            sources.append(registers[H] * 256 + registers[L])

    enter_call(cpu, 0x4C8C)
    run_to(cpu, RETURN, observe)
    assert sources == [address + offset for address in (0x4D4F, 0x4F11) for offset in range(150)]
    assert registers[SP] == STACK and memory.o7ffd == 0x1F
    assert bytes(memory.banks[7]) == expected
    assert bytes(memory[0x4FA7:0x4FB1]) == b'\x78\x78' + ENGINE[0xFA9:0xFB1]
    return expected


def cursor_for(side, count):
    byte, bit = divmod(count, 8)
    return ((0xC040 + byte, 0x80 >> bit) if side == 0 else (0xC05F - byte, 1 << bit))


def check_fill(cpu, expected):
    memory, registers = cpu.memory, cpu.registers
    for count in range(121):
        code = count % 16
        registers[A] = code
        call(cpu, 0x4FB1)
        selector = memory.o7ffd
        call(cpu, 0x4CD7)
        assert memory.o7ffd == selector and memory[0x5012] == memory[0x5013] == code
        for side in range(2):
            address, mask = cursor_for(side, count)
            if count < 120:
                for row in range(8):
                    offset = address - 0xC000 + 256 * row
                    expected[offset] ^= mask
            result_count = min(120, count + 1)
            cursor, bit_mask = cursor_for(side, result_count)
            assert memory[0x4FA9 + side] == result_count
            assert word(memory, 0x4FAB + 2 * side) == cursor
            assert memory[0x4FAF + side] == bit_mask
        assert bytes(memory.banks[7]) == expected
    return 121


def check_comparisons(cpu):
    memory = cpu.memory
    memory.out7ffd(0x1F)
    cases = 0
    for side, entry in enumerate((0x4CEF, 0x4D1E)):
        for shown in range(121):
            address, mask = cursor_for(side, shown)
            for target in range(121):
                memory[0x4FA7 + side], memory[0x4FA9 + side], memory[0x4FAF + side] = target, shown, mask
                put(memory, 0x4FAB + 2 * side, address.to_bytes(2, 'little'))
                points = [address + 256 * row for row in range(8)]
                initial = [memory[point] for point in points]
                call(cpu, entry)
                advance = shown < target
                assert memory[0x4FA9 + side] == shown + advance
                cursor, next_mask = cursor_for(side, shown + advance)
                assert word(memory, 0x4FAB + 2 * side) == cursor and memory[0x4FAF + side] == next_mask
                assert [memory[point] for point in points] == [value ^ (mask if advance else 0) for value in initial]
                cases += 1
    return cases


def main():
    cpu = init_prefix(0)
    rows = check_rows(cpu)
    image = check_templates(cpu)
    frames = check_fill(cpu, image)
    comparisons = check_comparisons(cpu)
    result = dict(passed=True, screen_row_cases=rows, physical_bitmap_bytes=600,
                  bitmap_addresses=[0x4D4F, 0x4DE5, 0x4E7B, 0x4F11],
                  bytes_read_during_initialization=300, continuous_updates=frames,
                  comparison_cases=comparisons, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveEngineMetersVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
