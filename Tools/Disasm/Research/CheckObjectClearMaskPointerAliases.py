"""Чтения хвостов MMASK при выходе класса за двадцать указателей MOTAB.

Документация: ../../../Docs/ControlsObjectProjection.md#маски-очистки-как-условные-указатели
"""
from hashlib import sha256
import json

from CheckControlsTextQueue import base_memory
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers


class MaskMemory(list):
    watching=False
    raster_trace=False

    def __getitem__(self,address):
        value=super().__getitem__(address)
        if self.watching and isinstance(address,int) and 0xE68D<=address<0xE6BD:
            self.reads.append(dict(pc=self.cpu.registers[PC],address=address,value=value))
        if self.raster_trace and isinstance(address,int) and 0<=address<0x4000:
            self.rom_reads.append(dict(pc=self.cpu.registers[PC],address=address,value=value))
        return value

    def __setitem__(self,address,value):
        if self.raster_trace:
            assert isinstance(address,int)
            self.raster_writes.append((address,value))
        super().__setitem__(address,value)


def check_zero_pointer_raster(all_phases=False):
    """Продолжение условного чтения нулевой пары, шесть пиксельных байтов берутся из настоящей ROM."""
    from CheckActionNoiseExit import ROM48, ROM128
    from pathlib import Path
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    base=base_memory()
    checked=0
    for region in json.loads((reports/'ControlFlow.json').read_bytes()):
        if region['name']!='Controls':continue
        for row in region['instructions']:
            if 0xE4B7<=row['address']<0xE65D:
                raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
                assert disk[start:start+len(raw)]==raw==bytes(base[row['address']:row['address']+len(raw)])
                checked+=1
    paths={'Source/Controls/Data/ObjectGlyphPointers.asm','Source/Controls/Data/ObjectPixelMasks.asm',
           'Source/Controls/Data/ObjectClearMasks.asm','Source/Controls/Data/ObjectGlyphs.asm'}
    tables=[row for row in json.loads((reports/'SourceMap.json').read_bytes()) if row['path'] in paths]
    assert len(tables)==4 and sum(row['length'] for row in tables)==672
    for row in tables:
        start=entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+row['length']]==bytes(base[row['origin']:row['origin']+row['length']])
    kinds = [kind + high for phase in range(8) for kind in (25+3*phase,26+3*phase)
             for high in (0,128)]
    assert len(kinds)==len(set(kinds))==32
    view_x_values=(0,4,8,12,16,24,32,40) if all_phases else (0,)
    observed_phases=set()
    profiles=[]
    for path in (ROM48,ROM128[1]):
        rom=Path(path).read_bytes()
        assert len(rom)==0x4000
        flat=list(base)
        flat[:0x4000]=rom
        cases=0
        for kind in kinds:
            for view_x,fill in ((x,f) for x in view_x_values for f in (0,0x55,0xAA,0xFF)):
                memory,cpu=execute_profile(flat,kind,False,view_x=view_x)
                assert cpu.registers[PC]==0xE60A
                # Расчёт X по исходному знаковому масштабированию, Y остаётся 144.
                quarter=view_x//4
                pixel_x=104+quarter+quarter//2+(quarter & 1)
                phase=pixel_x & 7
                source=6*phase
                destination=0x5040+pixel_x//8
                observed_phases.add(phase)
                assert cpu.registers[2:8]==[0,source,destination>>8,destination & 255,0,0]
                memory[0x4000:0x5B00]=[fill]*0x1B00
                expected=list(memory)
                left,right=flat[0xE68D+source:0xE68F+source]
                # Порядок вызовов памяти SkoolKit для PUSH не является порядком шинных циклов Z80.
                writes=[(0xBFFC,source),(0xBFFD,0)]
                for row in range(3):
                    address=destination+256*row
                    writes.extend(((address,(fill & left)|rom[source+2*row]),
                                   (address+1,(fill & right)|rom[source+2*row+1])))
                for address,value in writes:expected[address]=value
                memory.rom_reads=[];memory.raster_writes=[];memory.raster_trace=True
                for _ in range(150):
                    if cpu.registers[PC]==0xE4B7:break
                    cpu.run()
                else:raise AssertionError('Не завершены три строки значка')
                memory.raster_trace=False
                assert memory.raster_writes==writes and memory==expected
                assert [row['address'] for row in memory.rom_reads]==list(range(source,source+6))
                assert [row['value'] for row in memory.rom_reads]==list(rom[source:source+6])
                assert cpu.registers[SP]==0xBFFE and cpu.registers[6:8]==[0,source+5]
                cases+=1
        profiles.append(dict(ROM_sha256=sha256(rom).hexdigest(),cases=cases,
                             source_start=0,source_hex=rom[:48 if all_phases else 6].hex()))
    assert observed_phases==(set(range(8)) if all_phases else {0})
    report=dict(passed=True,profiles=profiles,cases=sum(row['cases'] for row in profiles),
        original_disk_sha256=manifest['sha256'],original_instructions_checked=checked,
        original_resource_bytes_checked=672,
        ClassCode_values=kinds,background_values=[0,0x55,0xAA,0xFF],glyph_phases=sorted(observed_phases),
        fixture_ViewPosition_X_High=list(view_x_values),registers_not_substituted_after_coordinate_prefix=True,
        original_filter_and_coordinate_prefix_executed=True,TargetIdentity=0,
        original_unknown_tail_bytes_preserved=True,real_ROM_bytes_used_as_pixels=True,
        six_pixel_writes_two_stack_writes_and_full_memory_compared=True,
        simulator_memory_callback_order_checked=True,Z80_bus_cycle_order_proved=False,
        fragment_start=0xE60A,fragment_stop=0xE4B7,SP_restored=True,
        natural_generation_of_alias_classes_proved=False,all_eight_phases_proved=all_phases,
        unknown_original_field_roles_proved=False,IRQ_executed=False,
        assembly_executed=False,native_execution=False)
    report_name='ObjectClearMaskZeroPointerAllPhasesVerification' if all_phases else 'ObjectClearMaskZeroPointerRasterVerification'
    (reports/(report_name+'.json')).write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(f"{report['cases']} профилей, нулевые пары выбирают шесть байтов ROM как пиксели.")
    return report


def execute_profile(flat,kind,forced,poison_address=None,view_x=0):
    memory=MaskMemory(flat)
    if poison_address is not None:memory[poison_address:poison_address+2]=[0x5A,0xA5]
    memory[0xA100:0xA140]=[0]*64
    memory[0xA112]=kind
    memory[0xA11B]=view_x
    memory[0xA140:0xA142]=[128,128]
    memory[0x9C2B]=255 if forced else 0
    memory[0xBFFE:0xC000]=[255,63]
    cpu=Simulator(memory);memory.cpu=cpu
    cpu.registers[:]=get_registers({'PC':0xE4B7,'SP':0xBFFE,'IX':0xA0C0,'IY':0x5C3A},None,False)
    memory.reads=[];memory.watching=True
    for _ in range(3000):
        if cpu.registers[PC] in (0x3FFF,0xE60A):break
        cpu.run()
    else:raise AssertionError(('Не достигнута граница',kind,forced))
    memory.watching=False
    return memory,cpu


def check_pixel_reads(flat):
    """Устанавливает адреса чтения каждой пары пикселей, включая переход через #FFFF.

    Документация: ../../../Docs/ControlsObjectProjection.md#чтение-пикселей-для-всех-кодов-класса
    """
    from collections import Counter
    sites = (0xE616, 0xE61C, 0xE634, 0xE63A, 0xE652, 0xE658)
    assert all(flat[pc] == 0xB6 for pc in sites)
    words = [flat[addr] | flat[addr + 1] << 8 for addr in range(0xE65D, 0xE75D, 2)]
    # размах источника от +0 до +47 включает все восемь фаз
    assert max(w for w in words if w < 0xE68D) == 0xC001
    assert min(w for w in words if w >= 0xE68D) == 0xE6BD
    assert len(words) == 128 and len(set(words)) == 42

    class RasterMemory(MaskMemory):
        def __getitem__(self, address):
            value = super().__getitem__(address)
            if isinstance(address, int):
                pc = self.cpu.registers[PC]
                if pc in sites and address != pc:
                    self.pixels.append((pc, address))
            return value

    memory = RasterMemory(flat)
    cpu = Simulator(memory)
    memory.cpu = cpu
    counts, crossing, regions = Counter(), {}, Counter()
    for forced in (False, True):
        for code in range(256):
            index = 1 if forced else code & 127
            address = 0xE65D + 2 * index
            word = words[index]
            for phase in range(8):
                # вход после фильтра и расчёта экранного адреса, проверяем также отсечённые классы
                memory[0x9C2B] = 255 if forced else 0
                memory[0xA112] = code
                cpu.registers[:] = get_registers({'PC':0xE5E5, 'SP':0xBFFE, 'IX':0xA100,
                                                   'DE':0x506D, '^DE':104 + phase}, None, False)
                memory.reads, memory.pixels, memory.watching = [], [], True
                cpu.run(stop=0xE4B7)
                memory.watching = False
                assert cpu.registers[PC] == 0xE4B7 and cpu.registers[SP] == 0xBFFE
                mask = 0xE68D + 6 * phase
                reads = [(0xE606, address), (0xE608, address + 1)] if 0xE68D <= address < 0xE6BD else []
                reads += [(0xE610, mask), (0xE612, mask + 1)]
                assert [(r['pc'], r['address']) for r in memory.reads] == reads
                first = word + 6 * phase
                assert memory.pixels == [(pc, (first + i) & 65535) for i, pc in enumerate(sites)]
                for _, location in memory.pixels:
                    assert not 0xE68D <= location < 0xE6BD
                    regions[location >> 14] += 1
                if first + 5 >= 65536:
                    entry = crossing.setdefault(index, dict(word=word, phases={}, codes=set()))
                    entry['codes'].add(code)
                    entry['phases'][phase] = [addr for _, addr in memory.pixels]
                counts['forced' if forced else 'by_class'] += 1
                counts['pixel_reads'] += len(memory.pixels)
                counts['mask_reads'] += 2
                counts['alias_pointer_reads'] += len(reads) - 2
    assert counts == dict(forced=2048, by_class=2048, pixel_reads=24576,
                          mask_reads=8192, alias_pointer_reads=768)
    assert set(crossing) == {33, 36, 39}
    for index, entry in crossing.items():
        assert entry['codes'] == {index, index + 128}
        entry['codes'] = sorted(entry['codes'])
    assert crossing[39]['phases'][1] == [65534, 65535, 0, 1, 2, 3]
    return dict(counts=counts, words=len(words), distinct_words=len(set(words)),
                pixel_reads_per_16K_window=dict(sorted(regions.items())),
                addresses_wrapping_into_rom=crossing, pixel_reads_from_MMASK=0,
                local_entry=0xE5E5, class_filter_executed=False,
                source_pixel_values_outside_resources_verified=False)


def check_clear_stride(flat, entry, disk):
    """Проверка общего шага фаз по покрытиям 12 рисунков и всем битам двух слов."""
    from functools import reduce
    from operator import and_, or_
    from CheckActionNoiseExit import ROM48, ROM128
    from pathlib import Path

    def original(addr, size):
        offset = entry['offset'] + addr - 0xDADE
        return disk[offset:offset+size]

    assert bytes(flat[0xE5E5:0xE8FD]) == original(0xE5E5, 0xE8FD-0xE5E5)
    targets = [int.from_bytes(original(a, 2), 'little') for a in range(0xE65D, 0xE685, 2)]
    shapes = sorted(set(targets))
    assert shapes == list(range(0xE6BD, 0xE8FD, 48))
    strips = (0x504D, 0x514D, 0x524D)
    memory = MaskMemory(flat)
    cpu = Simulator(memory)
    memory.cpu = cpu
    starts = [get_registers({'PC':0xE5E5, 'SP':0xBFFE, 'IX':0xA100, 'DE':strips[0], '^DE':104+p},
                            None, False) for p in range(8)]

    def draw(kind, phase, fill):
        memory[0xA112], memory[0x9C2B] = kind, 0
        for address in strips:
            memory[address:address+2] = [fill, fill]
        cpu.registers[:] = starts[phase]
        memory.reads = []
        memory.watching = True
        cpu.run(stop=0xE4B7)
        memory.watching = False
        assert cpu.registers[PC] == 0xE4B7 and cpu.registers[SP] == 0xBFFE
        return bytes(memory[a+i] for a in strips for i in (0, 1))

    mask_positions = []
    regular = bit_checks = 0
    for p in range(8):
        # Восстановление окна по всем строкам без использования таблицы очистки.
        rows = [int.from_bytes(original(t+6*p+2*y, 2), 'big') for t in shapes for y in range(3)]
        footprint = reduce(or_, rows)
        assert reduce(and_, rows) == 0 and footprint == 0xE000 >> p
        assert rows.count(0) == 1 and original(targets[9]+6*p+2, 2) == bytes(2)
        mask = (65535 ^ footprint).to_bytes(2, 'big')
        matches = [a for a in range(0xE65D, 0xE8FC) if original(a, 2) == mask]
        assert matches == [0xE68D+6*p]
        start, = matches
        mask_positions.append(start)
        # В пустой средней строке класса 9 на сплошном фоне видна сама маска.
        expected = bytes([255,255]) + mask + bytes([255,255])
        assert draw(9, p, 255) == expected
        for i in range(16):
            a, toggle = start + i//8, 1 << (i%8)
            memory[a] ^= toggle
            raster = draw(9, p, 255)
            memory[a] ^= toggle
            assert raster[2+i//8] ^ expected[2+i//8] == toggle
            bit_checks += 1
        # Изменение одного бита в любой из восьми фаз при штатных указателях.
        for k in range(20):
            pixels = draw(k, p, 255)
            state = cpu.registers[:]
            for q in range(8):
                for i in range(32):
                    a, toggle = 0xE68F + 6*q + i//8, 1 << (i%8)
                    memory[a] ^= toggle
                    candidate = draw(k, p, 255)
                    memory[a] ^= toggle
                    assert pixels == candidate and state == cpu.registers[:]
                    assert [(r['pc'], r['address']) for r in memory.reads] == [(0xE610,start), (0xE612,start+1)]
                    regular += 1
    assert bit_checks == 128 and regular == 40960
    # Обратный контроль. Номер фазы рисунка не зависит от номера пары, выбранной как указатель.
    profiles = []
    for path in (ROM48, ROM128[1]):
        rom = Path(path).read_bytes()
        assert len(rom) == 0x4000
        memory[:0x4000] = rom
        differences = []
        from_ram = 0
        for p in range(8):
            for q in range(8):
                for word in (0,1):
                    ptr = 0xE68F + 6*q + 2*word
                    for high in (0,128):
                        kind = 25 + 3*q + word + high
                        reference = draw(kind, p, 0)
                        assert reference == rom[p*6:p*6+6]
                        for bit in range(16):
                            a, toggle = ptr + bit//8, 1 << (bit%8)
                            memory[a] ^= toggle
                            source = (1 << bit) + 6*p
                            expected = bytes(memory[source:source+6])
                            raster = draw(kind, p, 0)
                            memory[a] ^= toggle
                            assert raster == expected and raster != reference
                            assert [(r['pc'],r['address']) for r in memory.reads] == [
                                (0xE606,ptr), (0xE608,ptr+1), (0xE610,mask_positions[p]), (0xE612,mask_positions[p]+1)]
                            differences.append(sum((x^y).bit_count() for x,y in zip(raster,reference)))
                            from_ram += source >= 0x4000
        assert len(differences) == 4096 and from_ram == 512
        profiles.append(dict(rom_sha256=sha256(rom).hexdigest(), cases=len(differences),
                             ram_sources=from_ram, rom_sources=len(differences)-from_ram,
                             changed_pixel_range=[min(differences),max(differences)]))
    return dict(unique_mask_addresses=mask_positions, masks_observed_via_middle_row=bit_checks,
                unchanged_pixels_and_registers=regular, ordinary_classes=20,
                conditional_word_tests=profiles, altered_data_in_model_only=True,
                natural_out_of_table_classes_proved=False)


def main():
    reports=ROOT/'Tools/Disasm/Reports'
    flat=base_memory()
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    source_map=json.loads((reports/'SourceMap.json').read_bytes())
    paths={'Source/Controls/Data/ObjectGlyphPointers.asm','Source/Controls/Data/ObjectPixelMasks.asm',
           'Source/Controls/Data/ObjectClearMasks.asm','Source/Controls/Data/ObjectGlyphs.asm'}
    tables=[row for row in source_map if row['path'] in paths]
    assert len(tables)==4 and sum(row['length'] for row in tables)==672
    for row in tables:
        start=entries[row['slot']]['offset']+row['offset']
        assert disk[start:start+row['length']]==bytes(flat[row['origin']:row['origin']+row['length']])
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    checked=0
    for region in flow:
        if region['name']!='Controls':continue
        for row in region['instructions']:
            if 0xE4B7<=row['address']<0xE65D:
                raw=bytes.fromhex(row['hex']);start=entries[row['slot']]['offset']+row['offset']
                assert disk[start:start+len(raw)]==raw==bytes(flat[row['address']:row['address']+len(raw)])
                checked+=1
    outcomes=[];aliases=[]
    for forced in (False,True):
        for kind in range(256):
            memory,cpu=execute_profile(flat,kind,forced)
            if kind in (20,21):
                assert cpu.registers[PC]==0x3FFF and cpu.registers[SP]==0xC000 and not memory.reads
                continue
            assert cpu.registers[PC]==0xE60A and cpu.registers[SP]==0xBFFE
            index=1 if forced else kind & 127
            address=0xE65D+2*index
            expected=flat[address]+256*flat[address+1]
            assert cpu.registers[6]*256+cpu.registers[7]==expected
            if 0xE68D<=address<0xE6BD:
                assert memory.reads==[dict(pc=pc,address=address+i,value=flat[address+i])
                                      for i,pc in enumerate((0xE606,0xE608))]
                phase,offset=divmod(address-0xE68D,6)
                item=dict(ClassCode=kind,phase=phase,phase_offset=offset,pointer_address=address,
                          pointer_value=expected,reads=memory.reads)
                outcomes.append(item)
                if offset in (2,4):aliases.append(item)
            else:assert not memory.reads
    assert len(outcomes)==48 and len(aliases)==32
    assert {item['phase'] for item in aliases}==set(range(8))
    assert {item['phase_offset'] for item in aliases}=={2,4}
    assert len({read['address'] for item in aliases for read in item['reads']})==32
    # Ненулевой контроль, обе половины каждой условно читаемой пары должны войти в HL в исходном порядке.
    for item in aliases:
        memory,cpu=execute_profile(flat,item['ClassCode'],False,item['pointer_address'])
        assert cpu.registers[PC]==0xE60A and cpu.registers[6]*256+cpu.registers[7]==0xA55A
        assert [row['value'] for row in memory.reads]==[0x5A,0xA5]
    pixels = check_pixel_reads(flat)
    result=dict(passed=True,original_disk_sha256=manifest['sha256'],cases=512,
                pixel_source_domain=pixels,
                phase_stride=check_clear_stride(flat, entries[23], disk),
                filter_and_coordinate_code_executed=True,original_instructions_checked=checked,
                original_resource_bytes_checked=672,nonzero_pointer_controls=32,
                nonzero_control_pointer=0xA55A,total_CPU_profiles_including_controls=544,
                all_ClassCode_bytes_and_both_target_identity_states=True,
                clear_mask_pointer_aliases=outcomes,unknown_tail_pointer_aliases=aliases,
                tail_alias_classes=[item['ClassCode'] for item in aliases],
                all_32_unknown_physical_bytes_read_as_pointer_parts=True,
                forced_icon1_has_no_clear_mask_pointer_aliases=True,
                pointer_profiles_stop_before_raster=True,
                fixture_coordinates=dict(component1B=0,component1D=0,component1F=0),
                natural_generation_of_alias_classes_proved=False,
                arbitrary_coordinates_and_all_registers_compared=False,
                assembly_executed=False,native_execution=False)
    (reports/'ObjectClearMaskPointerAliasesVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('512 основных и 32 контрольных профиля: хвосты MMASK условно читаются как слова указателей.')


if __name__=='__main__':main()
