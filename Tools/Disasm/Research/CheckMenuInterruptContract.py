"""Все байты задержки мигания RUN, регистры и XOR двух экранов.

Документация: ../../../Docs/StartArchiveMenu.md#полный-договор-прерывания-меню
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckArchiveEngineSource import ROOT, compare_source
from CheckBankStripArchiveConsumer import ExtendedMemory
from CheckStartArchiveMenu import PagingPorts
from CheckInsetFrame import bitmap_address
from CheckMusic import Simulator, get_registers
from CheckStationFlightCycle import put
from skoolkit.simutils import PC, SP, R, T, IFF, I, IM


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    raw = disk[0x87400:0x8B100]
    assert compare_source(raw,ROOT / 'Source/Files/45_RUN.inc',0x6000) == (491,47)
    memory = ExtendedMemory()
    put(memory,0x6000,raw)
    for page in (5,7):
        memory.banks[page][:0x1B00] = bytes((index*29+page*13)&255 for index in range(0x1B00))
    baseline = [bytes(bank) for bank in memory.banks]
    glyph = bytes(memory[0x9ACD:0x9AD5])
    cpu = Simulator(memory, config={'fast_ldir':False,'fast_djnz':False})
    memory.cpu = cpu
    ports = PagingPorts(memory)
    cpu.set_tracer(ports)
    profiles, cases, toggles = Counter(),0,0
    for count, selected, visible in product(range(256),(1,2),(0,1)):
        for bank,data in zip(memory.banks,baseline):
            bank[:] = data
        memory.out7ffd(0x15 if visible==0 else 0x1F)
        memory[0x6189],memory[0x62C8],memory[0x6228] = count,selected,visible
        put(memory,0x5BFC,bytes.fromhex('ff5b'))
        initial = get_registers(dict(PC=0x6179,SP=0x5BFC,HL=0x1357,DE=0x2468,BC=0x579B,
            AF=((count^0x59)<<8)|count,IX=0xABCD,IY=0x5C3A,
            **{'^HL':0x3579,'^DE':0x468A,'^BC':0x579B,'^AF':0xA55A}),None,False)
        initial[R],initial[T],initial[I],initial[IM],initial[IFF] = count,0x34567,0x5E,2,count&1
        expected = [bytearray(bank) for bank in memory.banks]
        next_count = (count-1)&255 if count else 7
        expected[5][0x2189] = next_count
        if count==0:
            for page in (5,7):
                for row,value in enumerate(glyph):
                    offset = bitmap_address(112+8*selected+row,105//8)-0x4000
                    expected[page][offset] ^= value
        wanted = initial.copy()
        wanted[PC],wanted[SP],wanted[IFF] = 0x5BFF,0x5BFE,1
        cpu.registers[:] = initial
        ports.writes.clear()
        M1 = 0
        for operations in range(1000):
            pc = cpu.registers[PC]
            if pc==0x5BFF:
                break
            opcode = memory[pc]
            assert not (opcode==0xED and memory[(pc+1)&65535]==0x4F)
            increment = 2 if opcode in (0xCB,0xDD,0xED,0xFD) else 1
            before_R = cpu.registers[R]
            cpu.run()
            assert cpu.registers[R] == (before_R&128)|((before_R+increment)&127)
            M1 += increment
        else:
            raise AssertionError(('Нет возврата',count,selected,visible))
        wanted[R] = (initial[R]&128)|((initial[R]+M1)&127)
        assert all(actual==value for cell,(actual,value) in enumerate(zip(cpu.registers,wanted)) if cell!=T)
        # Исключение только временных слов стека, их содержимое отдельно не предсказывается.
        expected[5][0x1BE0:0x1BFC] = memory.banks[5][0x1BE0:0x1BFC]
        assert all(bank==data for bank,data in zip(memory.banks,expected))
        if count:
            assert ports.writes==[] and memory.o7ffd==(0x15 if visible==0 else 0x1F)
            assert M1==35 and cpu.registers[T]-initial[T]==130+40+126
        else:
            assert ports.writes==[(0x7FFD,0x15|(visible<<3)),(0x7FFD,0x17|(visible<<3))]
            assert memory.o7ffd==0x17|(visible<<3)
            toggles += 1
        profiles[(bool(count==0),M1,cpu.registers[T]-initial[T])] += 1
        cases += 1
    assert cases==1024 and toggles==4
    result = dict(passed=True,cases=cases,toggle_cases=toggles,full_counter_domain=list(range(256)),
        selected_profiles=[1,2],visible_profiles=[0,1],original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_game_file_sha256=sha256((ROOT / 'Source/ArchiveRun/MenuInterrupt.asm').read_bytes()).hexdigest(),
        helpers_sha256={name:sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ('CheckBankStripArchiveConsumer.py','CheckStartArchiveMenu.py','CheckInsetFrame.py')},
        measured_profiles=[dict(toggle=toggle,M1=M1,T=cycles,cases=count)
            for (toggle,M1,cycles),count in profiles.items()],
        non_toggle_M1_and_T_independently_predicted=True,toggle_T_measured_not_independently_predicted=True,
        registers_except_T_compared=True,R_checked_per_instruction_and_whole_call=True,
        all_16_banks_compared_outside_temporary_stack=True,banked_screen_window_compared=True,
        temporary_stack_exclusion=[0x5BE0,0x5BFC],temporary_stack_byte_oracle_not_claimed=True,
        expected_two_screen_XOR_computed_from_original_glyph=True,
        initial_AF_R_IFF_coupled_to_counter=True,prepared_IRQ_frame_hardware_acceptance_not_executed=True,
        nested_IRQ_NMI_not_executed=True,assembly_executed=False,native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/MenuInterruptContractVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=cases,profiles=result['measured_profiles'])))


if __name__=='__main__':
    main()
