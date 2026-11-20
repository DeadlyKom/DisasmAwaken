"""Умножитель ENGINE, ../../../Docs/Scene1PixelPairs.md#контракт-байтово-словного-умножения."""
from hashlib import sha256
import json

from CheckArchiveEngineSource import ARCHIVE, DISK_OFFSET, ORIGIN, PHYSICAL_SIZE, ROOT, compare_source
from CheckMusic import Simulator, get_registers, PC, SP


def main():
    raw=(ARCHIVE/'46_ENGINE.C.sectors.bin').read_bytes()
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert raw==disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    assert compare_source(raw)==(1325,653)
    # Проверка полного исходного тела, CB 12 является RL D, а не RLD через память.
    code=bytes.fromhex('0608210000CB3F300119CB23CB1210F5C9')
    assert raw[0x502D-ORIGIN:0x503E-ORIGIN]==code
    memory=[(index*37+19)&255 for index in range(65536)]
    memory[ORIGIN:ORIGIN+len(raw)]=raw;memory[0x7F40:0x7F42]=[0xFF,0x3F]
    before=memory.copy();cpu=Simulator(memory,config={'fast_ldir':False,'fast_djnz':False})
    initial=get_registers(dict(PC=0x502D,SP=0x7F40,IX=0x2468,IY=0x5C3A,
        **{'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0}),None,False)
    # Каждый множитель и каждое слово представлены, но их полный совместный домен не перебирается.
    profiles={(multiplier,(((73*multiplier+19*low)&255)<<8)|low)
              for multiplier in range(256) for low in range(256)}
    edge_words=(0,1,0xFF,0x100,0x101,0x7FFF,0x8000,0x8001,0xFF00,0xFFFE,0xFFFF)
    profiles.update((multiplier,word) for multiplier in range(256) for word in edge_words)
    words=set();multipliers=set();cases=0;flags=set()
    for multiplier,word in sorted(profiles):
        initial[0]=multiplier;initial[1]=cases&255
        initial[2]=(cases*19)&255;initial[3]=(cases*29+17)&255
        initial[4:8]=[word>>8,word&255,(cases*37)&255,(cases*53)&255]
        initial[14]=cases&255;initial[15]=(cases*73)&255;initial[26]=cases&1;initial[27]=cases%3
        cpu.registers[:]=initial;registers=cpu.registers
        for _ in range(60):
            if registers[PC]==0x3FFF:break
            cpu.run()
        else:raise AssertionError(('Нет возврата',multiplier,word))
        low=word&255
        expected_flags=(low&0xA8)|(0x40 if low==0 else 0)|(4 if low.bit_count()%2==0 else 0)|((word>>8)&1)
        assert (registers[6]*256+registers[7],registers[4]*256+registers[5],
                registers[2],registers[3],registers[0],registers[1],registers[SP])==(
                    (multiplier*word)&65535,(word<<8)&65535,0,initial[3],0,expected_flags,0x7F42)
        for index in (*range(8,12),14,*range(16,24),26,27):assert registers[index]==initial[index]
        cost=67+multiplier.bit_count()
        assert registers[15]==((initial[15]&128)|((initial[15]+cost)&127))
        assert registers[25]-initial[25]==414+6*multiplier.bit_count()
        words.add(word);multipliers.add(multiplier);flags.add(expected_flags);cases+=1
    assert cases==65536+len(edge_words)*255 and len(words)==65536 and len(multipliers)==256
    assert memory==before
    report=dict(passed=True,cases=cases,original_engine_sha256=sha256(raw).hexdigest(),
        original_engine_matches_disk=True,own_original_instruction_bytes_checked=len(code),
        distinct_input_DE_words=len(words),distinct_input_A_values=len(multipliers),
        full_A_DE_cartesian_product_exhausted=False,all_A_on_eleven_edge_words=True,
        result_and_exact_final_flags_checked=True,unchanged_memory_checked=True,
        main_and_preserved_registers_SP_R_and_base_T_checked=True,
        IFF0_and_IFF1_without_interrupt_requests_checked=True,
        M1_formula='67+popcount(A0)',base_T_formula='414+6*popcount(A0)',
        scope='Исходный 502D..503D, подготовленный стек 7F40 с возвратом 3FFF. Без IRQ/NMI и аппаратных задержек. Все A и все DE представлены по отдельности, полный совместный домен не исчерпан. Вызывающие расчёты сцены и полный кадр не исполнялись.',
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ArchiveByteWordMultiplyVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2));return report


if __name__=='__main__':main()
