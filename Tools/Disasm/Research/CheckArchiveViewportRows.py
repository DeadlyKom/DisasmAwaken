"""Контракт группы строк ENGINE, ../../../Docs/Scene1PixelPairs.md#регистры-и-стоимость-переноса-группы-строк."""
from collections import Counter
from hashlib import sha256
import json

from CheckArchiveEngineSource import ARCHIVE, DISK_OFFSET, ORIGIN, PHYSICAL_SIZE, ROOT, compare_source
from CheckMusic import Simulator, get_registers, PC, SP


class Writes(list):
    recording=False

    def __setitem__(self,address,value):
        if self.recording:
            assert isinstance(address,int)
            self.writes.append((address,value))
        super().__setitem__(address,value)


def main():
    raw=(ARCHIVE/'46_ENGINE.C.sectors.bin').read_bytes()
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw==disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    count,structured=compare_source(raw)
    assert count==1325
    # Сверка всех исходных команд, включая изменяемый операнд шага и относительный переход.
    # Последовательность после ADD HL,BC содержит DEC A, JR NZ и RET.
    expected_code=bytes.fromhex('D5')+bytes.fromhex('EDA0')*32+bytes.fromhex('D115010000093D20B6C9')
    assert raw[0x4A00-ORIGIN:0x4A4B-ORIGIN]==expected_code
    base=[(index*37+19)&255 for index in range(65536)]
    base[ORIGIN:ORIGIN+len(raw)]=raw
    profiles={(rows,0x8000,60,column) for rows in range(256) for column in (0x80,0xE0)}
    profiles.update((rows,source,step,column)
        for rows in (0,1,2,7,8,255) for source in (0,0x7FF0,0xFFD0,0xFFFF)
        for step in (0,1,60,0xFF00,0xFFFF) for column in (0x80,0xE0))
    cases=0;all_counts=set();max_writes=0
    for rows,source,step,column in sorted(profiles):
        memory=Writes(base);memory[0x4A44:0x4A46]=step.to_bytes(2,'little')
        memory[0x7F40:0x7F42]=[0xFF,0x3F]
        initial=get_registers(dict(PC=0x4A00,SP=0x7F40,HL=source,DE=0xD700+column,
            BC=(cases*977)&65535,AF=(rows<<8)|(cases&255),IX=0x2468,IY=0x5C3A,
            **{'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0}),None,False)
        initial[14]=cases&255;initial[15]=(cases*73)&255;initial[26]=cases&1;initial[27]=cases%3
        wanted=list(memory);wanted_writes=[];hl=source;de=0xD700+column
        iterations=rows or 256;carry=0
        def write(address,value):
            if address>0x3FFF:
                wanted[address]=value;wanted_writes.append((address,value))
        # Независимый последовательный перенос, включая перекрытие данных и временный PUSH DE.
        for _ in range(iterations):
            write(0x7F3E,de&255);write(0x7F3F,de>>8)
            for offset in range(32):
                target=(de+offset)&65535
                assert not 0x4A00<=target<0x4A4B and not 0x7F3E<=target<0x7F42
                write(target,wanted[hl]);hl=(hl+1)&65535
            de=(((de>>8)-1)&255)*256+(de&255)
            carry=int(hl+step>65535);hl=(hl+step)&65535
        cpu=Simulator(memory,config={'fast_ldir':False,'fast_djnz':False})
        cpu.registers[:]=initial;memory.recording=True;memory.writes=[]
        for _ in range(10000):
            if cpu.registers[PC]==0x3FFF:break
            cpu.run()
        else:raise AssertionError(('Нет возврата',rows,source,step,column))
        registers=cpu.registers
        assert list(memory)==wanted,(rows,source,step,column,'память')
        assert Counter(memory.writes)==Counter(wanted_writes),(rows,source,step,column,'записи')
        assert (registers[6]*256+registers[7],registers[4]*256+registers[5],
                registers[2]*256+registers[3],registers[0],registers[1],registers[SP])==(
                    hl,de,step,0,0x42|carry,0x7F42)
        for index in (*range(8,12),14,*range(16,24),26,27):assert registers[index]==initial[index],index
        cost=71*iterations+1
        assert registers[15]==((initial[15]&128)|((initial[15]+cost)&127))
        assert registers[25]-initial[25]==574*iterations+5
        max_writes=max(max_writes,len(memory.writes));all_counts.add(rows);cases+=1
    assert cases==752 and all_counts==set(range(256))
    report=dict(passed=True,cases=cases,original_engine_sha256=sha256(raw).hexdigest(),
        original_engine_matches_disk=True,registered_engine_instructions_checked=count,
        own_original_instruction_bytes_checked=len(expected_code),all_byte_row_counts=True,
        zero_row_count_executes_256=True,full_memory_exact_write_values_and_multiplicity_checked=True,
        HL_DE_BC_AF_SP_R_and_base_T_checked=True,preserved_registers_checked=True,
        IFF0_and_IFF1_without_interrupt_requests_checked=True,
        max_observed_byte_writes=max_writes,
        M1_formula='71*N+1',base_T_formula='574*N+5',
        scope='Неизменённая процедура 4A00..4A4A, изменяется только штатный операнд шага 4A44. Подготовленная память, стек 7F40, DE=D780/D7E0, назначения не пересекают код и стек. Записи в 0000..3FFF игнорируются моделью ROM. Все счётчики, выбранные источники и шаги, без IRQ/NMI. Не доказывает все совместные входы, временные задержки реальной памяти или полный кадр.',
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ArchiveViewportRowsVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return report


if __name__=='__main__':main()
