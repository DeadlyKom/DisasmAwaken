"""Проверка адреса поля интерфейсного элемента по оригинальным инструкциям #9EED."""

from pathlib import Path
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Tools/Disasm/Research/vendor/skoolkit-10.1"))
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, A, F, H, L, SP


def inspect_station_tail_flag_aliases():
    """Условное чтение хвоста через неверный индекс владельца, без изменения хвостовых байтов.

    Документация: ../../../Docs/UnclassifiedRanges.md
    Документация: ../../../Docs/Interface.md
    """
    from CheckRowHighlight import make_context
    from skoolkit.simutils import PC
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==4)
    station,_,banks=make_context()
    assert bytes(station)==disk[entry['offset']:entry['offset']+entry['allocated_length']]
    layout=json.loads((ROOT/'Tools/Disasm/Reports/SourceMap.json').read_bytes())
    tail=[row for row in layout if row['slot']==4 and 0x94DE<=row['offset']<0xA000]
    assert [(row['offset'],row['length']) for row in tail]==[(0x94DE,1452),(0x9A8A,1398)]
    assert b''.join((ROOT/row['path']).read_bytes() for row in tail)==station[0x94DE:]
    physical=next(row for row in layout if row['path']=='Source/Station/Data/InterfaceItems.asm')
    assert physical['offset']==0x90FD and physical['length']==46*16+1
    assert station[0x93DD]==0x80
    template=[0]*65536
    template[0x4000:0x8000]=banks[5];template[0x8000:0xC000]=banks[2];template[0xC000:]=banks[0]
    class Memory(list):
        recording=False
        def __getitem__(self,index):
            value=super().__getitem__(index)
            if self.recording and isinstance(index,int) and 0xF4DE<=index<0x10000:
                self.reads.append((self.registers[PC],index,value))
            return value
        def __setitem__(self,index,value):
            if self.recording and isinstance(index,int) and 0xF4DE<=index<0x10000:
                self.writes.append((self.registers[PC],index,value))
            super().__setitem__(index,value)
    results=[]
    # Поиск всех восьмибитных индексов, чьё поле Flags попадает в область от #F4DE до конца банка.
    aliases=[(index,(0xF0FD+16*index+4)&65535) for index in range(256)
             if 0xF4DE<=((0xF0FD+16*index+4)&65535)<0x10000]
    assert [index for index,_ in aliases]==list(range(62,240))
    for index,address in aliases:
        memory=Memory(template);memory.reads=[];memory.writes=[]
        memory[0x6307:0x6309]=[100,100]
        memory[0x8600:0x8900]=[0]*768;memory[0x8600+32*12+12]=1
        memory[0x8500:0x8502]=[index,0]
        memory[0x7FFE:0x8000]=[255,63]
        cpu=Simulator(memory)
        cpu.registers[:]=get_registers(dict(PC=0x6413,SP=0x7FFE,IY=0x5C3A),None,False)
        memory.registers=cpu.registers;memory.recording=True
        # Проверка реального DrawPointer до первого чтения Flags, дальнейшая неверная запись не обрабатывается.
        for _ in range(100):
            if cpu.registers[PC]==0x6431:break
            cpu.run()
        else:raise AssertionError(('Первое чтение Flags не достигнуто',index))
        memory.recording=False
        assert cpu.registers[H]*256+cpu.registers[L]==address
        assert memory.reads==[(0x6430,address,0)] and memory.writes==[]
        assert memory[0xF4DE:]==template[0xF4DE:]
        results.append(dict(owner_table_index=index,address=address,value=cpu.registers[A]))
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],cases=len(results),
        physical_station_tail=[row['path'] for row in tail],station_bank_context=0,original_interface_records=46,
        cell_owner_code=1,index_pair_high_byte=0,original_DrawPointer_start=0x6413,
        first_flag_read_PC=0x6430,stop_PC=0x6431,reads=results,tail_writes=0,
        original_tail_bytes_preserved=True,invalid_owner_indices_supplied=True,
        normal_game_origin_of_these_indices_proved=False,
        full_DrawPointer_or_callback_executed=False,physical_paging_emulated=False,
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/StationTailOwnerFlagAliasesVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=len(results),conditional_tail_reads=len(results))))


def inspect_boot_bound_item_indices():
    """Штатное восстановление геометрии и привязка всех индексов, без дальнейшего запуска станции.

    Документация: ../../../Docs/Interface.md
    Документация: ../../../Docs/UnclassifiedRanges.md
    """
    from CheckRowHighlight import make_context
    from skoolkit.simutils import PC,C,IXh,IXl
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==4)
    station,_,banks=make_context()
    assert bytes(station)==disk[entry['offset']:entry['offset']+entry['allocated_length']]
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code=[row for region in flow if region['name']=='StationBoot' for row in region['instructions']
          if 0x4254<=row['address']<0x4278]
    assert code[0]['operation']=='CALL #CB7F'
    class Memory(list):
        recording=False
        def __setitem__(self,index,value):
            if self.recording:
                assert isinstance(index,int)
                self.writes.append((self.registers[PC],index,value))
            super().__setitem__(index,value)
    memory=Memory([0]*65536)
    memory[0x4000:0x8000]=banks[5];memory[0x8000:0xC000]=banks[2];memory[0xC000:]=banks[0]
    # Проверка исходных команд перед помещением загрузочного участка по его адресу исполнения.
    for row in code:
        raw=bytes.fromhex(row['hex'])
        assert station[row['offset']:row['offset']+len(raw)]==raw
        memory[row['address']:row['address']+len(raw)]=raw
    functions=json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_bytes())
    paths={row['address']:row['path'] for row in functions if row['region']=='Station'}
    items=[];expected=[]
    for index in range(46):
        record=0xF0FD+16*index
        handler=memory[record+12]+256*memory[record+13]
        assert memory[handler]==0x21 and memory[record+8]!=0x80
        items.append(dict(index=index,record=record,draw_handler=handler,
            operand=handler+1,source=paths[handler]))
        expected.extend(((0x426E,handler+1,index),(0x4270,handler+2,0)))
    assert len({item['draw_handler'] for item in items})==46
    original_tail=memory[0xF4DE:];memory.writes=[]
    cpu=Simulator(memory)
    cpu.registers[:]=get_registers(dict(PC=0x4254,SP=0xBFFE,IY=0x5C3A),None,False)
    memory.registers=cpu.registers;memory.recording=True;steps=0
    for _ in range(3000):
        if cpu.registers[PC]==0x4278:break
        cpu.run();steps+=1
    else:raise AssertionError('Привязка индексов не завершилась')
    memory.recording=False
    # Проверка всех привязок, геометрии и точного полного числа записей этого участка.
    actual=[row for row in memory.writes if row[0] in (0x426E,0x4270)]
    assert actual==expected and len(memory.writes)==278
    for item in items:
        record=item['record'];operand=item['operand']
        assert memory[operand:operand+2]==[item['index'],0]
        assert memory[record:record+4]==memory[record+8:record+12]
    assert memory[0xF3DD]==0x80 and memory[0xF4DE:]==original_tail
    assert cpu.registers[C]==46 and cpu.registers[IXh]*256+cpu.registers[IXl]==0xF3DD
    assert cpu.registers[SP]==0xBFFE
    # Проверка абсолютных записей во все байты привязанных операндов, включая словное перекрытие.
    operands={address for item in items for address in (item['operand'],item['operand']+1)}
    widths=dict(A=1,HL=2,DE=2,BC=2,SP=2,IX=2,IY=2)
    entries={row['slot']:row for row in manifest['entries']}
    source_map=json.loads((ROOT/'Tools/Disasm/Reports/SourceMap.json').read_bytes())
    absolute_candidates=[];instructions_checked=0
    for region in flow:
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex']);physical=entries[row['slot']]['offset']+row['offset']
            assert disk[physical:physical+len(raw)]==raw
            instructions_checked+=1
            match=re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)',row['operation'])
            if not match:continue
            target=int(match[1],16)
            overlap=[(target+i)&65535 for i in range(widths[match[2]]) if ((target+i)&65535) in operands]
            if not overlap:continue
            assert region['name'] in ('Intro','Action')
            path=next(part['path'] for part in source_map if part['slot']==row['slot']
                      and part['offset']<=row['offset']<part['offset']+part['length'])
            assert bytes(memory[row['address']:row['address']+len(raw)])!=raw
            absolute_candidates.append(dict(region=region['name'],**row,source=path,
                overlapping_operand_bytes=overlap,current_station_writer_bytes_differ=True,
                context='другой загруженный код, не инструкция текущего станционного образа'))
    assert [(row['region'],row['address']) for row in absolute_candidates]==[
        ('Intro',0x6C05),('Intro',0x6DC5),('Action',0x7EC7),('Action',0x7EE9)]
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
        original_boot_start=0x4254,stop_PC=0x4278,original_CPU_steps=steps,
        restored_interface_records=46,bound_draw_handlers=items,binding_writes=len(actual),
        total_CPU_writes=278,prepared_indices=list(range(46)),high_index_bytes_all_zero=True,
        end_marker_preserved=True,unclassified_tail_preserved=True,
        absolute_writer_instructions_physically_checked=instructions_checked,
        absolute_operand_overlap_candidates=absolute_candidates,
        Station_and_StationBoot_absolute_operand_writers=0,
        indirect_block_stack_or_generated_later_writers_exhausted=False,
        later_index_writers_or_owner_map_history_exhausted=False,
        full_station_boot_executed=False,physical_paging_emulated=False,
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/StationBootBoundItemIndicesVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,records=46,binding_writes=92,total_writes=278,steps=steps)))


def main():
    manifest = json.loads((ROOT / "Tools/Disasm/Disk/Manifest.json").read_text(encoding="utf-8"))
    entry = next(e for e in manifest["entries"] if e["slot"] == 4)
    source = (ROOT / (entry["path"] + ".sectors.bin")).read_bytes()
    memory = [0] * 65536
    memory[0x6000:0x6000 + len(source)] = source
    memory[0xBFFE:0xC000] = [0xFF, 0x3F]
    simulator = Simulator(memory)
    initial = get_registers({"SP": 0xBFFE, "BC": 0x2468, "DE": 0x369C,
                             "IX": 0x47AD, "IY": 0x5C3A, "^HL": 0x58BE,
                             "^DE": 0x69CF, "^BC": 0x7AD0, "^AF": 0x8BE1}, None, False)
    cases = 0
    # Проверка всех восьмибитных индексов со всеми смещениями и полного HL с меняющимся смещением.
    for index in range(65536):
        fields = range(256) if index < 256 else ((index * 73 + 19) & 255,)
        for field in fields:
            simulator.registers[:] = initial
            simulator.registers[H], simulator.registers[L] = index >> 8, index & 255
            simulator.registers[A], simulator.registers[F] = field, (index ^ field) & 255
            simulator.run(start=0x9EED, stop=0x3FFF)
            expected = (0xF0FD + 16 * index + field) & 65535
            page = 0xF0 + int(field >= 3)
            flags = (page & 0xA8) | (4 if page.bit_count() % 2 == 0 else 0)
            if (simulator.registers[H] * 256 + simulator.registers[L], simulator.registers[A],
                    simulator.registers[F], simulator.registers[SP]) != (expected, page, flags, 0xC000):
                raise ValueError("Не совпал указатель поля или выходной AF")
            for reg in (*range(2, 6), *range(8, 12), *range(16, 24)):
                if simulator.registers[reg] != initial[reg]:
                    raise ValueError("Изменён сохраняемый регистр")
            cases += 1
    # Проверка отдельного последовательного входа со смещением Flags для всех 16-битных индексов.
    flags_cases = 0
    for index in range(65536):
        simulator.registers[:] = initial
        simulator.registers[H], simulator.registers[L] = index >> 8, index & 255
        simulator.registers[A], simulator.registers[F] = index & 255, index >> 8
        simulator.run(start=0x9EEB, stop=0x3FFF)
        if (simulator.registers[H]*256+simulator.registers[L], simulator.registers[A],
                simulator.registers[F], simulator.registers[SP]) != ((0xF101+16*index) & 65535, 0xF1, 0xA0, 0xC000):
            raise ValueError("Не совпал последовательный вход указателя Flags")
        for reg in (*range(2, 6), *range(8, 12), *range(16, 24)):
            if simulator.registers[reg] != initial[reg]:
                raise ValueError("Вход Flags изменил сохраняемый регистр")
        flags_cases += 1
    report = {"method": "original_z80_bytes_against_item_address_formula", "cases": cases,
              "flags_entry_cases": flags_cases,
              "passed": True, "source_sha256": hashlib.sha256(source).hexdigest(),
              "all_byte_indices_and_offsets_checked": True, "all_word_indices_sampled": True,
              "dereference_or_item_validity_checked": False, "assembly_executed": False}
    (ROOT / "Tools/Disasm/Reports/ItemFieldVerification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
