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
            if 0xE4B7<=row['address']<0xE60A:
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
    result=dict(passed=True,original_disk_sha256=manifest['sha256'],cases=512,
                filter_and_coordinate_code_executed=True,original_instructions_checked=checked,
                original_resource_bytes_checked=672,nonzero_pointer_controls=32,
                nonzero_control_pointer=0xA55A,total_CPU_profiles_including_controls=544,
                all_ClassCode_bytes_and_both_target_identity_states=True,
                clear_mask_pointer_aliases=outcomes,unknown_tail_pointer_aliases=aliases,
                tail_alias_classes=[item['ClassCode'] for item in aliases],
                all_32_unknown_physical_bytes_read_as_pointer_parts=True,
                forced_icon1_has_no_clear_mask_pointer_aliases=True,
                stop_before_regular_clear_mask_load_and_icon_raster=True,
                fixture_coordinates=dict(component1B=0,component1D=0,component1F=0),
                natural_generation_of_alias_classes_proved=False,
                arbitrary_coordinates_and_all_registers_compared=False,
                assembly_executed=False,native_execution=False)
    (reports/'ObjectClearMaskPointerAliasesVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('512 основных и 32 контрольных профиля: хвосты MMASK условно читаются как слова указателей.')


if __name__=='__main__':main()
